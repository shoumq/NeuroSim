package main

import (
	"bytes"
	"context"
	"crypto/rand"
	"database/sql"
	"encoding/csv"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"strings"
	"sync"
	"syscall"
	"time"

	"github.com/gorilla/websocket"
	_ "github.com/jackc/pgx/v5/stdlib"
)

type server struct {
	db     *sql.DB
	worker string
	client *http.Client
	ctx    context.Context
	wg     sync.WaitGroup
}
type record struct {
	ID      string          `json:"id"`
	Kind    string          `json:"kind"`
	Created time.Time       `json:"created"`
	Config  json.RawMessage `json:"config"`
	Result  json.RawMessage `json:"result"`
}

func env(k, fallback string) string {
	if s := os.Getenv(k); s != "" {
		return s
	}
	return fallback
}
func send(w http.ResponseWriter, code int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(code)
	json.NewEncoder(w).Encode(v)
}
func fail(w http.ResponseWriter, code int, msg string) {
	send(w, code, map[string]string{"detail": msg})
}
func (s *server) call(ctx context.Context, method, path string, body io.Reader) (json.RawMessage, int, error) {
	req, err := http.NewRequestWithContext(ctx, method, s.worker+path, body)
	if err != nil {
		return nil, 0, err
	}
	req.Header.Set("Content-Type", "application/json")
	resp, err := s.client.Do(req)
	if err != nil {
		return nil, 0, err
	}
	defer resp.Body.Close()
	data, err := io.ReadAll(io.LimitReader(resp.Body, 32<<20))
	if err == nil && !json.Valid(data) {
		err = errors.New("worker returned invalid JSON")
	}
	return data, resp.StatusCode, err
}
func (s *server) proxy(w http.ResponseWriter, r *http.Request) {
	data, code, err := s.call(r.Context(), r.Method, strings.TrimPrefix(r.URL.Path, "/api"), http.MaxBytesReader(w, r.Body, 1<<20))
	if err != nil {
		fail(w, 502, "Worker unavailable")
		return
	}
	send(w, code, data)
}
func (s *server) read(ctx context.Context, id, kind string) (record, error) {
	var v record
	err := s.db.QueryRowContext(ctx, "SELECT id,kind,created,config,result FROM runs WHERE id=$1 AND kind=$2", id, kind).Scan(&v.ID, &v.Kind, &v.Created, &v.Config, &v.Result)
	return v, err
}
func (s *server) persist(id string, data json.RawMessage) error {
	_, err := s.db.ExecContext(s.ctx, "UPDATE runs SET result=$1 WHERE id=$2", string(data), id)
	return err
}
func (s *server) track(id string) {
	s.wg.Add(1)
	go func() {
		defer s.wg.Done()
		ticker := time.NewTicker(350 * time.Millisecond)
		defer ticker.Stop()
		for {
			select {
			case <-s.ctx.Done():
				return
			case <-ticker.C:
				data, code, err := s.call(s.ctx, "GET", "/jobs/"+id, nil)
				if err != nil {
					continue
				}
				if code == 404 {
					data = json.RawMessage(`{"status":"failed","error":"Worker restarted before result was recorded"}`)
				} else if code != 200 {
					continue
				}
				if err = s.persist(id, data); err != nil {
					slog.Error("save job", "id", id, "error", err)
					continue
				}
				var progress struct{ Status string }
				json.Unmarshal(data, &progress)
				if progress.Status != "running" {
					s.call(s.ctx, "DELETE", "/jobs/"+id, nil)
					return
				}
			}
		}
	}()
}
func (s *server) newRun(w http.ResponseWriter, r *http.Request) {
	kind := r.PathValue("kind")
	var config json.RawMessage
	if strings.HasSuffix(r.URL.Path, "/replay") {
		v, err := s.read(r.Context(), r.PathValue("id"), kind)
		if err != nil {
			fail(w, 404, "Run missing")
			return
		}
		config = v.Config
	} else {
		data, err := io.ReadAll(http.MaxBytesReader(w, r.Body, 1<<20))
		if err != nil || !json.Valid(data) {
			fail(w, 400, "Expected JSON configuration")
			return
		}
		config = data
	}
	id := rand.Text()
	_, err := s.db.ExecContext(r.Context(), "INSERT INTO runs(id,kind,config,result) VALUES($1,$2,$3,$4)", id, kind, string(config), `{"status":"running"}`)
	if err != nil {
		fail(w, 503, "Database unavailable")
		return
	}
	data, code, err := s.call(s.ctx, "PUT", "/"+kind+"/"+id, bytes.NewReader(config))
	if err != nil || code >= 300 {
		detail := "Worker unavailable"
		if err == nil {
			detail = string(data)
		} else {
			code = 502
		}
		failed, _ := json.Marshal(map[string]string{"status": "failed", "error": detail})
		if e := s.persist(id, failed); e != nil {
			slog.Error("record failed dispatch", "error", e)
		}
		if err == nil {
			send(w, code, data)
		} else {
			fail(w, code, detail)
		}
		return
	}
	var accepted struct {
		Config   json.RawMessage
		Progress json.RawMessage
	}
	if err = json.Unmarshal(data, &accepted); err != nil || len(accepted.Config) == 0 {
		s.track(id)
		fail(w, 502, "Worker returned an invalid dispatch response")
		return
	}
	_, err = s.db.ExecContext(s.ctx, "UPDATE runs SET config=$1 WHERE id=$2", string(accepted.Config), id)
	s.track(id)
	if err != nil {
		fail(w, 503, "Unable to persist resolved configuration")
		return
	}
	send(w, 202, map[string]any{"id": id, "result": accepted.Progress})
}
func (s *server) list(w http.ResponseWriter, r *http.Request) {
	rows, err := s.db.QueryContext(r.Context(), "SELECT id,kind,created,config,result FROM runs WHERE kind=$1 ORDER BY created DESC LIMIT 100", r.PathValue("kind"))
	if err != nil {
		fail(w, 503, "Database unavailable")
		return
	}
	defer rows.Close()
	out := []record{}
	for rows.Next() {
		var v record
		if err = rows.Scan(&v.ID, &v.Kind, &v.Created, &v.Config, &v.Result); err != nil {
			break
		}
		out = append(out, v)
	}
	if err != nil || rows.Err() != nil {
		fail(w, 503, "Cannot read runs")
		return
	}
	send(w, 200, out)
}
func (s *server) detail(w http.ResponseWriter, r *http.Request) {
	v, err := s.read(r.Context(), r.PathValue("id"), r.PathValue("kind"))
	if errors.Is(err, sql.ErrNoRows) {
		fail(w, 404, "Run missing")
		return
	}
	if err != nil {
		fail(w, 503, "Database unavailable")
		return
	}
	if strings.HasSuffix(r.URL.Path, "/csv") {
		var res struct {
			Status string
			Rows   []map[string]any
		}
		if json.Unmarshal(v.Result, &res) != nil || res.Status != "completed" {
			fail(w, 409, "Evaluation incomplete")
			return
		}
		w.Header().Set("Content-Type", "text/csv")
		w.Header().Set("Content-Disposition", `attachment; filename="neurosim-results.csv"`)
		cw := csv.NewWriter(w)
		cols := []string{"controller", "seed", "wait", "queue", "throughput", "travel", "completion", "changes"}
		cw.Write(cols)
		for _, row := range res.Rows {
			line := []string{}
			for _, col := range cols {
				line = append(line, fmt.Sprint(row[col]))
			}
			cw.Write(line)
		}
		cw.Flush()
		return
	}
	send(w, 200, v)
}
func (s *server) stream(w http.ResponseWriter, r *http.Request) {
	kind, id := r.PathValue("kind"), r.PathValue("id")
	if kind != "training" && kind != "experiments" && kind != "simulations" {
		fail(w, 404, "Unknown stream")
		return
	}
	up := websocket.Upgrader{}
	conn, err := up.Upgrade(w, r, nil)
	if err != nil {
		return
	}
	defer conn.Close()
	ctx, cancel := context.WithCancel(r.Context())
	defer cancel()
	conn.SetReadLimit(1024)
	go func() {
		defer cancel()
		for {
			if _, _, e := conn.ReadMessage(); e != nil {
				return
			}
		}
	}()
	tick := time.NewTicker(200 * time.Millisecond)
	defer tick.Stop()
	for {
		var data []byte
		if kind == "simulations" {
			var code int
			data, code, err = s.call(ctx, "GET", "/simulations/"+id, nil)
			if code != 200 {
				return
			}
		} else {
			var v record
			v, err = s.read(ctx, id, kind)
			data = v.Result
		}
		if err != nil {
			return
		}
		conn.SetWriteDeadline(time.Now().Add(3 * time.Second))
		if conn.WriteMessage(websocket.TextMessage, data) != nil {
			return
		}
		select {
		case <-tick.C:
		case <-ctx.Done():
			return
		case <-s.ctx.Done():
			return
		}
	}
}
func (s *server) routes() http.Handler {
	m := http.NewServeMux()
	m.HandleFunc("GET /api/health", s.proxy)
	m.HandleFunc("GET /api/models", s.proxy)
	m.HandleFunc("POST /api/simulations", s.proxy)
	m.HandleFunc("GET /api/simulations/{id}", s.proxy)
	m.HandleFunc("DELETE /api/simulations/{id}", s.proxy)
	m.HandleFunc("POST /api/simulations/{id}/control", s.proxy)
	allowed := func(h http.HandlerFunc) http.HandlerFunc {
		return func(w http.ResponseWriter, r *http.Request) {
			k := r.PathValue("kind")
			if k != "training" && k != "experiments" {
				fail(w, 404, "Unknown resource")
				return
			}
			h(w, r)
		}
	}
	m.HandleFunc("GET /api/{kind}", allowed(s.list))
	m.HandleFunc("POST /api/{kind}", allowed(s.newRun))
	m.HandleFunc("GET /api/{kind}/{id}", allowed(s.detail))
	m.HandleFunc("GET /api/{kind}/{id}/csv", allowed(s.detail))
	m.HandleFunc("POST /api/{kind}/{id}/replay", allowed(s.newRun))
	m.HandleFunc("POST /api/{kind}/{id}/cancel", allowed(func(w http.ResponseWriter, r *http.Request) {
		if _, err := s.read(r.Context(), r.PathValue("id"), r.PathValue("kind")); err != nil {
			fail(w, 404, "Run missing")
			return
		}
		b, c, e := s.call(r.Context(), "POST", "/jobs/"+r.PathValue("id")+"/cancel", nil)
		if e != nil {
			fail(w, 502, "Worker unavailable")
			return
		}
		send(w, c, b)
	}))
	m.HandleFunc("GET /ws/{kind}/{id}", s.stream)
	m.Handle("GET /", http.FileServer(http.Dir(env("WEB_DIR", "../web/dist"))))
	return m
}
func main() {
	slog.SetDefault(slog.New(slog.NewJSONHandler(os.Stdout, nil)))
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	db, err := sql.Open("pgx", os.Getenv("DATABASE_URL"))
	if err != nil {
		panic(err)
	}
	defer db.Close()
	_, err = db.ExecContext(ctx, `CREATE TABLE IF NOT EXISTS runs(id text PRIMARY KEY,kind text NOT NULL,created timestamptz DEFAULT now(),config jsonb NOT NULL,result jsonb NOT NULL)`)
	if err != nil {
		panic(err)
	}
	s := server{db: db, worker: env("WORKER_URL", "http://localhost:8000"), client: &http.Client{Timeout: 20 * time.Second}, ctx: ctx}
	rows, err := db.QueryContext(ctx, "SELECT id FROM runs WHERE result->>'status'='running'")
	if err != nil {
		panic(err)
	}
	for rows.Next() {
		var id string
		if rows.Scan(&id) == nil {
			s.track(id)
		}
	}
	rows.Close()
	httpd := http.Server{Addr: env("LISTEN_ADDR", ":8080"), Handler: s.routes(), ReadHeaderTimeout: 5 * time.Second, IdleTimeout: 60 * time.Second}
	go func() {
		<-ctx.Done()
		shutdown, c := context.WithTimeout(context.Background(), 5*time.Second)
		defer c()
		httpd.Shutdown(shutdown)
	}()
	slog.Info("listening", "address", httpd.Addr)
	if err = httpd.ListenAndServe(); err != nil && err != http.ErrServerClosed {
		panic(err)
	}
	stop()
	s.wg.Wait()
}

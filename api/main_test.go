package main

import (
	"context"
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestSimulationProxy(t *testing.T) {
	worker := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/simulations/x" {
			t.Error(r.URL.Path)
		}
		w.WriteHeader(404)
		w.Write([]byte(`{"detail":"missing"}`))
	}))
	defer worker.Close()
	s := server{worker: worker.URL, client: worker.Client(), ctx: context.Background()}
	w := httptest.NewRecorder()
	s.routes().ServeHTTP(w, httptest.NewRequest("GET", "/api/simulations/x", nil))
	if w.Code != 404 {
		t.Fatal(w.Code)
	}
}

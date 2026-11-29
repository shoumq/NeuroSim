<script setup lang="ts">
import { onMounted, onUnmounted, ref } from "vue";
import { Plus, Minus, Maximize, Navigation2 } from "lucide-vue-next";
import type { State } from "./store";
import { junctionLabel } from "./i18n";
const props = defineProps<{ state?: State; selected: number }>();
const emit = defineEmits<{ select: [number] }>();
const canvas = ref<HTMLCanvasElement>(),
  wrap = ref<HTMLElement>(),
  zoom = ref(1);
let frame = 0,
  nodes: { x: number; y: number }[] = [],
  lastTick = -1,
  arrived = 0,
  lastSession = "";
let current = new Map<
    number,
    { node: number; side: number; progress: number }
  >(),
  previous = new Map(current);
const palette = ["#6ae1b2", "#88b5de", "#efc37e", "#dddcd6", "#b5a0d7"];
function draw(now: number) {
  const el = canvas.value;
  if (!el) return;
  const ctx = el.getContext("2d")!,
    w = el.clientWidth,
    h = el.clientHeight,
    dpr = window.devicePixelRatio || 1;
  if (el.width !== Math.round(w * dpr) || el.height !== Math.round(h * dpr)) {
    el.width = Math.round(w * dpr);
    el.height = Math.round(h * dpr);
  }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.fillStyle = "#182722";
  ctx.fillRect(0, 0, w, h);
  const s = props.state;
  if (s) {
    if (lastTick !== s.t || lastSession !== s.id) {
      previous =
        lastSession === s.id && lastTick === s.t - 1 ? current : new Map();
      current = new Map(s.vehicles.map((v) => [v.id, v]));
      lastTick = s.t;
      lastSession = s.id;
      arrived = now;
    }
    const cols = s.cols,
      rows = s.rows,
      dx = (w / (cols + 0.8)) * zoom.value,
      dy = (h / (rows + 0.85)) * zoom.value;
    function axis(
      coords: number[] | undefined,
      count: number,
      mid: number,
      spacing: number,
      index: number,
    ) {
      if (!coords?.length || count === 1 || index < 0 || index >= count)
        return mid + (index - (count - 1) / 2) * spacing;
      return (
        mid +
        ((coords[index] - coords[0]) / (coords[count - 1] - coords[0]) - 0.5) *
          (count - 1) *
          spacing
      );
    }
    const x = (i: number) =>
      axis(s.config.x_coords as number[], cols, w / 2, dx, i);
    const y = (j: number) =>
      axis(s.config.y_coords as number[], rows, h / 2, dy, j);
    const road = Math.max(16, Math.min(32, dx * 0.18, dy * 0.24)),
      half = road / 2;
    const rect = (
      a: number,
      b: number,
      c: number,
      d: number,
      color: string,
    ) => {
      ctx.fillStyle = color;
      ctx.fillRect(a, b, c, d);
    };
    const line = (
      a: number,
      b: number,
      c: number,
      d: number,
      color: string,
      width: number,
    ) => {
      ctx.beginPath();
      ctx.moveTo(a, b);
      ctx.lineTo(c, d);
      ctx.strokeStyle = color;
      ctx.lineWidth = width;
      ctx.stroke();
    };
    // City blocks are procedural cartography; only the arterial network carries simulated traffic.
    for (let j = -1; j < rows; j++)
      for (let i = -1; i < cols; i++) {
        const left = x(i) + half + 5,
          top = y(j) + half + 5,
          bw = x(i + 1) - x(i) - road - 10,
          bh = y(j + 1) - y(j) - road - 10;
        if (bw < 8 || bh < 8) continue;
        rect(left, top, bw, bh, "#22342e");
        const nx = Math.max(2, Math.floor(bw / 48)),
          ny = Math.max(2, Math.floor(bh / 34));
        for (let b = 0; b < ny; b++)
          for (let a = 0; a < nx; a++) {
            const k = Math.abs((i + 4) * 197 + (j + 3) * 89 + a * 23 + b * 47),
              cx = left + (a * bw) / nx + 3,
              cy = top + (b * bh) / ny + 3;
            const cw = bw / nx - 6,
              ch = bh / ny - 6;
            if (k % 7 === 0 || k % 11 === 0) {
              rect(cx, cy, cw, ch, "#263e31");
              for (let t = 0; t < 5; t++) {
                ctx.beginPath();
                ctx.arc(
                  cx + 3 + (((k + t * 17) % 97) / 100) * (cw - 6),
                  cy + 3 + (((k + t * 31) % 91) / 100) * (ch - 6),
                  3 + (k % 3),
                  0,
                  Math.PI * 2,
                );
                ctx.fillStyle = "#36503b";
                ctx.fill();
              }
            } else {
              const inset = k % 5;
              rect(cx + 2, cy + 3, cw - inset, ch, "#1c2b27");
              rect(
                cx,
                cy,
                cw - inset,
                ch - 2,
                ["#36443e", "#30403a", "#394740", "#32423b"][k % 4],
              );
              rect(cx + 1, cy + 1, cw - inset - 2, 1, "#4a5750");
              if (cw > 20) {
                rect(
                  cx + 4,
                  cy + 4,
                  Math.max(3, cw * 0.22),
                  Math.max(2, ch * 0.25),
                  "#405047",
                );
                rect(cx + cw * 0.53, cy + 4, 3, 4, "#293a32");
              }
            }
          }
      }
    const links = s.config.links as number[][] | undefined;
    const linked = (a: number, b: number) =>
      !links?.length ||
      links.some(([i, j]) => (i === a && j === b) || (i === b && j === a));
    const roadLine = (a: number, b: number, c: number, d: number) => {
      line(a, b, c, d, "#506158", road + 4);
      line(a, b, c, d, "#27302f", road);
      ctx.setLineDash([6, 8]);
      line(a, b, c, d, "#7c7960", 1);
      ctx.setLineDash([]);
    };
    for (let j = 0; j < rows; j++)
      for (let i = 0; i < cols; i++) {
        const id = j * cols + i;
        if (!i) roadLine(0, y(j), x(i), y(j));
        if (!j) roadLine(x(i), 0, x(i), y(j));
        if (i === cols - 1 || linked(id, id + 1))
          roadLine(x(i), y(j), i === cols - 1 ? w : x(i + 1), y(j));
        if (j === rows - 1 || linked(id, id + cols))
          roadLine(x(i), y(j), x(i), j === rows - 1 ? h : y(j + 1));
      }
    nodes = [];
    for (const n of s.nodes) {
      const cx = x(n.id % cols),
        cy = y(Math.floor(n.id / cols));
      nodes.push({ x: cx, y: cy });
      rect(cx - half - 2, cy - half - 2, road + 4, road + 4, "#2c3532");
      for (let d = 0; d < 4; d++) {
        ctx.save();
        ctx.translate(cx, cy);
        ctx.rotate((d * Math.PI) / 2);
        for (let z = -half + 2; z < half - 1; z += 4)
          rect(z, -half - 5, 2, 4, "#97a69b");
        const light = n.yellow
          ? "#ffc267"
          : n.phase === d % 2
            ? "#77e5ac"
            : "#f28176";
        rect(-half - 5, -half - 7, 4, 7, "#17211d");
        rect(-half - 4, -half - 6, 2.5, 4, light);
        if (n.queues[d] > 2)
          rect(
            -half + 1,
            -half - 9 - Math.min(n.queues[d], 20) * 2,
            2,
            Math.min(n.queues[d], 20) * 2,
            "#cf9c57",
          );
        ctx.restore();
      }
      ctx.fillStyle = "#152520";
      ctx.fillRect(cx + half + 6, cy - half - 18, 33, 15);
      ctx.strokeStyle = n.id === props.selected ? "#80d4ad" : "#536c5c";
      ctx.strokeRect(cx + half + 6, cy - half - 18, 33, 15);
      ctx.font = '9px "IBM Plex Mono", monospace';
      ctx.fillStyle = "#d4e4da";
      ctx.fillText(
        junctionLabel(n.id),
        cx + half + 10,
        cy - half - 7,
      );
    }
    for (const v of s.vehicles) {
      const p = nodes[v.node],
        i = v.node % cols,
        j = Math.floor(v.node / cols);
      const length = [
        y(j) - y(j - 1),
        x(i + 1) - x(i),
        y(j + 1) - y(j),
        x(i) - x(i - 1),
      ][v.side];
      const frac =
        s.status === "running"
          ? Math.min(1, ((now - arrived) / 1000) * s.speed)
          : 0;
      const old = previous.get(v.id);
      const progress =
        s.status === "running" && old?.node === v.node && old.side === v.side
          ? old.progress + (v.progress - old.progress) * frac
          : v.progress;
      ctx.save();
      ctx.translate(p.x, p.y);
      ctx.rotate((v.side * Math.PI) / 2);
      rect(
        -half * 0.66,
        -half - 8 - (1 - progress) * (length - road - 12),
        Math.max(3, road * 0.16),
        8,
        palette[v.id % 5],
      );
      ctx.restore();
    }
    for (const incident of s.incidents) {
      const p = nodes[incident.node];
      ctx.save();
      ctx.translate(p.x, p.y);
      ctx.rotate((incident.side * Math.PI) / 2);
      rect(-half, -half - 9, half, 3, "#ff965b");
      ctx.restore();
    }
  }
  frame = requestAnimationFrame(draw);
}
function select(e: MouseEvent) {
  const box = canvas.value!.getBoundingClientRect();
  let best = 0,
    dist = Infinity;
  nodes.forEach((n, i) => {
    const d = Math.hypot(n.x - e.clientX + box.left, n.y - e.clientY + box.top);
    if (d < dist) {
      dist = d;
      best = i;
    }
  });
  emit("select", best);
}
onMounted(() => (frame = requestAnimationFrame(draw)));
onUnmounted(() => cancelAnimationFrame(frame));
</script>
<template>
  <div ref="wrap" class="map-wrap">
    <canvas
      ref="canvas"
      aria-label="Интерактивная карта дорожной сети. Выберите перекрёсток для просмотра."
      @click="select"
    ></canvas>
    <div class="map-tag"><i class="dot mint"></i> ВИД СЕТИ</div>
    <div class="compass"><Navigation2 :size="15" /> С</div>
    <div class="map-scale"><span></span>1 квартал</div>
    <div class="map-tools">
      <button title="Приблизить" @click="zoom = Math.min(1.6, zoom + 0.15)">
        <Plus /></button
      ><button title="Отдалить" @click="zoom = Math.max(0.65, zoom - 0.15)">
        <Minus /></button
      ><button title="Показать всю сеть" @click="zoom = 1"><Maximize /></button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted, watch } from "vue";
import * as echarts from "echarts/core";
import { LineChart, BarChart } from "echarts/charts";
import { GridComponent, TooltipComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
echarts.use([
  LineChart,
  BarChart,
  GridComponent,
  TooltipComponent,
  CanvasRenderer,
]);
const props = defineProps<{
  values: number[];
  labels: string[];
  bars?: boolean;
}>();
const el = ref<HTMLElement>();
let chart: echarts.ECharts, observer: ResizeObserver;
function paint() {
  chart?.setOption(
    {
      grid: { top: 12, right: 18, bottom: 24, left: 42 },
      tooltip: { trigger: "axis" },
      xAxis: {
        type: "category",
        data: props.labels,
        axisLabel: { color: "#697972", fontSize: 10, hideOverlap: true },
        axisLine: { lineStyle: { color: "#d8e0db" } },
        axisTick: { show: false },
      },
      yAxis: {
        type: "value",
        splitNumber: 3,
        axisLabel: { color: "#697972", fontSize: 10 },
        splitLine: { lineStyle: { color: "#e9eeeb" } },
      },
      series: [
        {
          type: props.bars ? "bar" : "line",
          data: props.values,
          showSymbol: props.values.length < 3,
          barMaxWidth: 48,
          itemStyle: { color: "#27845d" },
          lineStyle: { width: 2 },
          areaStyle: { color: "#c7e9d5", opacity: 0.55 },
        },
      ],
    },
    true,
  );
}
onMounted(() => {
  chart = echarts.init(el.value!);
  observer = new ResizeObserver(() => chart.resize());
  observer.observe(el.value!);
  paint();
});
watch(() => [props.values, props.labels, props.bars], paint);
onUnmounted(() => {
  observer.disconnect();
  chart.dispose();
});
</script>
<template><div ref="el" class="chart"></div></template>

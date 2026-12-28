<script setup lang="ts">
import { computed } from "vue";
import { Workflow, ScanEye, CircleCheck, Timer } from "@lucide/vue";
import { duration, seconds, type Run } from "./model";
const props = defineProps<{ runs: Run[] }>();
function summarize(runs: Run[]) {
  const done = runs.filter(
    (r) => r.verified_at || ["BLOCKED", "FAILED"].includes(r.status),
  );
  const passed = done.filter(
    (r) => r.verified_at && r.status !== "BLOCKED" && r.status !== "FAILED",
  );
  return [
    runs.length,
    runs.filter((r) => r.status === "WAITING_APPROVAL").length,
    done.length ? Math.round((100 * passed.length) / done.length) : 0,
    done.length ? done.reduce((a, r) => a + seconds(r), 0) / done.length : 0,
  ];
}
const metrics = computed(() => {
  const history = props.runs.slice().reverse();
  const stats = summarize(history);
  return [
    "Total runs",
    "Awaiting review",
    "Verification rate",
    "Avg. duration",
  ].map((title, i) => {
    const data = history
      .map((_, index) => summarize(history.slice(0, index + 1))[i])
      .slice(-20);
    const min = Math.min(...data),
      range = Math.max(...data) - min || 1;
    const points = data.map((v, j) => [
      2 + (j * 92) / (data.length - 1 || 1),
      32 - (26 * (v - min)) / range,
    ]);
    let path = "";
    points.forEach(([x, y], j) => {
      if (j === 0) {
        path = "M" + x + " " + y;
        return;
      }
      const [px, py] = points[j - 1],
        mid = (px + x) / 2;
      path += " C" + mid + " " + py + " " + mid + " " + y + " " + x + " " + y;
    });
    const value =
      i === 3 ? duration(stats[i]) : i === 2 ? stats[i] + "%" : stats[i];
    return {
      title,
      value,
      path,
      end: points.at(-1),
      icon: [Workflow, ScanEye, CircleCheck, Timer][i],
      color: ["#75dfbe", "#ffc275", "#94afff", "#b79afa"][i],
      hint: [
        "All runs in this view",
        "Patches awaiting a decision",
        "Verified runs divided by finished verification attempts",
        "Mean time from queue to verification or stop",
      ][i],
    };
  });
});
</script>
<template>
  <div class="metrics">
    <article
      class="metric panel"
      v-for="(m, i) in metrics"
      :key="m.title"
      :title="m.hint + ' · Trend by run'"
      :style="{ '--metric': m.color }"
    >
      <div><component :is="m.icon" :size="17" />{{ m.title }}</div>
      <strong>{{ m.value }}</strong>
      <svg
        v-if="m.end && runs.length > 1"
        viewBox="0 0 100 42"
        aria-hidden="true"
      >
        <defs>
          <linearGradient :id="'m' + i" x2="0" y2="1">
            <stop stop-color="currentColor" stop-opacity=".25" />
            <stop offset="1" stop-color="currentColor" stop-opacity="0" />
          </linearGradient>
        </defs>
        <path :d="m.path + ' L94 42 L2 42Z'" :fill="'url(#m' + i + ')'" />
        <path
          fill="none"
          :d="m.path"
          stroke="currentColor"
          stroke-width="2"
          stroke-linecap="round"
        />
        <circle :cx="m.end[0]" :cy="m.end[1]" r="2.6" fill="currentColor" />
      </svg>
    </article>
  </div>
</template>

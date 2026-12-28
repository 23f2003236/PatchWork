<script setup lang="ts">
import { onMounted, onUnmounted, ref, computed } from "vue";
import {
  Check,
  ArrowLeft,
  GitBranch,
  Clock3,
  RotateCcw,
  FileCode2,
  X,
  Radio,
  Copy,
  ShieldCheck,
  TriangleAlert,
} from "@lucide/vue";
import Status from "./Status.vue";
import {
  api,
  seconds,
  duration,
  active,
  changes,
  type Run,
  type Revision,
  type Progress,
} from "./model";
const props = defineProps<{ taskId: string }>();
const emit = defineEmits<{ refresh: []; back: []; repeat: [id: string] }>();
const run = ref<Run>(),
  rev = ref<Revision>(),
  events = ref<Progress[]>([]),
  problem = ref(""),
  tab = ref("Patch"),
  pending = ref(""),
  busy = ref(false),
  copied = ref(false),
  connected = ref(false);
const dialog = ref<HTMLDialogElement>();
const label: Record<string, string> = {
  approve: "Approve & simulate",
  reject: "Reject patch",
  cancel: "Cancel run",
};
const explanation: Record<string, string> = {
  approve:
    "This approves the displayed revision and queues a local draft simulation. No GitHub pull request will be created.",
  reject: "This closes the review permanently. You can start a new run later.",
  cancel:
    "This stops further work on this run. An isolated check already in progress may finish.",
};
const terminal = computed(
  () =>
    !!run.value &&
    !active.includes(run.value.status) &&
    run.value.status !== "WAITING_APPROVAL",
);
let stream: EventSource | undefined,
  destroyed = false,
  timer: number;
async function read() {
  try {
    const data = await api<Run>("tasks/" + props.taskId);
    if (destroyed) return;
    if (!run.value || data.version >= run.value.version) run.value = data;
    if (data.revision && !rev.value)
      rev.value = await api<Revision>(
        "runs/" + data.id + "/revisions/" + data.revision.number,
      );
    problem.value = "";
  } catch (e) {
    problem.value = (e as Error).message;
    rev.value = undefined;
    run.value = undefined;
    events.value = [];
    stream?.close();
  }
}
function subscribe() {
  if (!run.value || destroyed) return;
  const url =
    "/api/v1/runs/" +
    run.value.id +
    "/events?after=" +
    (events.value.at(-1)?.seq || 0);
  stream = new EventSource(url);
  stream.onopen = () => (connected.value = true);
  stream.onerror = () => {
    connected.value = false;
    stream?.close();
    if (!destroyed && !terminal.value)
      timer = window.setTimeout(async () => {
        await read();
        subscribe();
      }, 2000);
  };
  for (const kind of [
    "queued",
    "verifying",
    "check.started",
    "check.finished",
    "recovered",
    "review.ready",
    "blocked",
    "stopped",
    "approved",
    "rejected",
    "cancelled",
    "publishing",
    "draft.simulated",
  ]) {
    stream.addEventListener(kind, (e) => {
      const event: Progress = JSON.parse((e as MessageEvent).data);
      if (event.seq <= (events.value.at(-1)?.seq || 0)) return;
      events.value.push(event);
      if (run.value && event.seq > run.value.version) {
        read();
        if (kind !== "check.finished" && kind !== "check.started")
          emit("refresh");
      }
    });
  }
}
async function retry() {
  clearTimeout(timer);
  stream?.close();
  await read();
  subscribe();
}
onMounted(retry);
onUnmounted(() => {
  destroyed = true;
  clearTimeout(timer);
  stream?.close();
});
function confirm(action: string) {
  pending.value = action;
  dialog.value?.showModal();
}
async function decide() {
  if (!run.value || busy.value) return;
  busy.value = true;
  try {
    const path = "runs/" + run.value.id;
    if (pending.value === "cancel") await api(path + "/cancel", {});
    else if (rev.value) {
      const { revision, base_sha, patch_digest, evidence_digest } = rev.value;
      await api(path + "/decision", {
        decision: pending.value,
        revision,
        base_sha,
        patch_digest,
        evidence_digest,
      });
    }
    await read();
    emit("refresh");
  } catch (e) {
    problem.value = (e as Error).message;
  } finally {
    busy.value = false;
    dialog.value?.close();
  }
}
async function copy() {
  try {
    await navigator.clipboard.writeText(rev.value!.diff);
    copied.value = true;
    window.setTimeout(() => (copied.value = false), 1600);
  } catch {
    problem.value = "Clipboard unavailable. Select the patch to copy it.";
  }
}
const lines = computed(() => {
  let a = 0,
    b = 0;
  return (rev.value?.diff.trimEnd() || "").split("\n").map((text) => {
    const match = text.match(/^@@ -(\d+).* \+(\d+)/);
    if (match) {
      a = +match[1];
      b = +match[2];
    }
    const header =
      !!match || text.startsWith("--- ") || text.startsWith("+++ ");
    const add = !header && text.startsWith("+"),
      del = !header && text.startsWith("-");
    return {
      text,
      kind: header ? "hunk" : add ? "add" : del ? "del" : "",
      old: header || add ? "" : a++,
      new: header || del ? "" : b++,
    };
  });
});
function eventTitle(e: Progress) {
  if (e.payload.check)
    return (
      e.payload.check +
      " · " +
      (e.payload.outcome?.replaceAll("_", " ").toLowerCase() || "started")
    );
  return e.kind.replaceAll(".", " ");
}
</script>
<template>
  <button class="textbtn" @click="emit('back')"><ArrowLeft /> All runs</button>
  <div v-if="problem" class="notice">
    {{ problem }} <button @click="retry">Retry</button>
  </div>
  <template v-if="run">
    <div class="pagehead detailtitle">
      <div>
        <div class="meta">
          <span class="mono">#{{ run.serial_no }}</span
          ><Status :status="run.status" />
        </div>
        <h1>{{ run.issue }}</h1>
        <div class="meta">
          <GitBranch />{{ run.full_name }} · {{ run.base_ref }}
          <span class="mono">{{ run.base_sha.slice(0, 8) }}</span> <Clock3 />{{
            duration(seconds(run))
          }}
        </div>
      </div>
      <div class="buttons">
        <button
          v-if="run.actions.includes('cancel')"
          class="secondary"
          @click="confirm('cancel')"
        >
          Cancel run</button
        ><button
          v-if="terminal"
          class="secondary"
          @click="emit('repeat', run.repository_id)"
        >
          <RotateCcw />New run
        </button>
      </div>
    </div>
    <div v-if="run.stop_code" class="notice">
      <TriangleAlert />{{ run.stop_code.replaceAll("_", " ") }} · No draft was
      created
    </div>
    <div class="overview">
      <div class="stack">
        <section class="panel">
          <div class="panelhead">
            <div class="tabs">
              <button
                v-for="t in ['Patch', 'Checks', 'Evidence']"
                :class="{ chosen: t === tab }"
                @click="tab = t"
                :key="t"
              >
                {{ t }}
              </button>
            </div>
            <button v-if="rev && tab === 'Patch'" @click="copy">
              <Copy />{{ copied ? "Copied" : "Copy diff" }}
            </button>
          </div>
          <template v-if="rev">
            <template v-if="tab === 'Patch'">
              <div class="file">
                <FileCode2 />{{ rev.diff.split("\n")[0].slice(6)
                }}<span class="gain end">+{{ changes(rev.diff)[0] }}</span
                ><span class="loss">−{{ changes(rev.diff)[1] }}</span>
              </div>
              <div class="code">
                <div v-for="(line, i) in lines" :class="line.kind" :key="i">
                  <span>{{ line.old }}</span
                  ><span>{{ line.new }}</span
                  ><code>{{ line.text }}</code>
                </div>
              </div>
              <div class="checkline" v-if="rev.review.passed">
                <ShieldCheck /> Static review passed
                <button class="end" @click="tab = 'Checks'">
                  Inspect checks →
                </button>
              </div>
            </template>
            <div v-if="tab === 'Checks'" class="checks">
              <div
                v-for="attempt in [
                  {
                    number: 0,
                    source: 'original',
                    checks: rev.baseline,
                    failure: '',
                    review: undefined,
                  },
                  ...rev.attempts,
                ]"
                :key="attempt.number"
              >
                <h3>
                  {{
                    attempt.number
                      ? "Attempt " + attempt.number
                      : "Base snapshot"
                  }}
                  · {{ attempt.source.replaceAll("_", " ") }}
                </h3>
                <div class="health" v-for="c in attempt.checks" :key="c.check">
                  {{ c.check }} <small v-if="c.count">{{ c.count }} tests</small
                  ><b
                    class="end mono"
                    :class="
                      c.outcome === 'PASS'
                        ? 'gain'
                        : c.outcome === 'FAIL'
                          ? 'loss'
                          : ''
                    "
                    >{{ c.outcome.replaceAll("_", " ") }}</b
                  >
                </div>
                <p v-if="attempt.failure" class="loss">
                  {{ attempt.failure.replaceAll("_", " ") }}
                </p>
                <p v-for="f in attempt.review?.findings" :key="f.code">
                  {{ f.path }} · line {{ f.line }} · {{ f.code }}
                </p>
              </div>
            </div>
            <div v-if="tab === 'Evidence'" class="checks">
              <h3>Revision {{ rev.revision }}</h3>
              <p>Base snapshot</p>
              <code>{{ rev.base_sha }}</code>
              <p>Patch SHA-256</p>
              <code>{{ rev.patch_digest }}</code>
              <p>Evidence SHA-256</p>
              <code>{{ rev.evidence_digest }}</code>
            </div></template
          >
          <div v-else class="blank">
            {{
              active.includes(run.status)
                ? "Waiting for verification results…"
                : "No revision available."
            }}
          </div>
        </section>
        <section
          v-if="run.actions.includes('approve') && rev"
          class="panel decision"
        >
          <h2>Ready for review</h2>
          <p>
            Approval simulates a draft locally. Your repository stays unchanged.
          </p>
          <div class="buttons">
            <button class="secondary reject" @click="confirm('reject')">
              <X />Reject</button
            ><button class="primary" @click="confirm('approve')">
              <Check />Approve &amp; simulate
            </button>
          </div>
        </section>
        <section v-if="run.publication" class="panel decision">
          <h2>Local draft · {{ run.publication.state.toLowerCase() }}</h2>
          <p class="mono">{{ run.publication.branch }}</p>
          <p>No external pull request was created.</p>
        </section>
        <div class="meta" v-if="run.usage">
          {{ run.usage.checks }} Docker checks ·
          {{ duration(run.usage.latency_ms / 1000) }} execution ·
          {{ run.usage.model_calls }} model calls
        </div>
      </div>
      <section class="panel timeline">
        <div class="panelhead">
          <h2>Run timeline</h2>
          <div v-if="!terminal" class="meta">
            <Radio />{{ connected ? "Live" : "Connecting" }}
          </div>
        </div>
        <ol>
          <li
            v-for="e in [...events].reverse()"
            :key="e.seq"
            :class="{
              failure: e.payload.outcome === 'FAIL' || e.payload.reason,
            }"
          >
            <b>{{ eventTitle(e) }}</b><small
              >{{ new Date(e.emitted_at).toLocaleTimeString() }}
              <template v-if="e.payload.latency_ms"
                >· {{ e.payload.latency_ms }} ms</template
              ></small
            >
          </li>
        </ol>
      </section>
    </div>
    <dialog ref="dialog">
      <div class="dialogbody">
        <h2>{{ label[pending] }}?</h2>
        <p>{{ explanation[pending] }}</p>
        <p class="mono" v-if="rev">
          Revision {{ rev.revision }} · {{ rev.patch_digest.slice(0, 12) }}
        </p>
        <div class="buttons">
          <button class="secondary" @click="dialog?.close()">Go back</button
          ><button class="primary" :disabled="busy" @click="decide">
            {{ label[pending] }}
          </button>
        </div>
      </div>
    </dialog>
  </template>
</template>

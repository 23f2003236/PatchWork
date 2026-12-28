<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, nextTick, watch } from "vue";
import {
  LayoutDashboard,
  Workflow,
  Inbox,
  BookOpen,
  Settings2,
  Search,
  Bell,
  Plus,
  ChevronRight,
  ChevronDown,
  PanelLeft,
  ArrowRight,
  ArrowUpRight,
  GitBranch,
  GitPullRequest,
  Layers,
  CalendarDays,
  X,
  Check,
  FolderGit2,
  RefreshCw,
  Command,
  Activity,
  Server,
  Database,
  Zap,
} from "@lucide/vue";
import {
  api,
  age,
  labels,
  nameOf,
  changes,
  type Run,
  type Repo,
  type Revision,
} from "./model";
import Metrics from "./Metrics.vue";
import Status from "./Status.vue";
import Landscape from "./Landscape.vue";
import Detail from "./Detail.vue";

const user = ref(""),
  online = ref(false),
  ready = ref(false),
  error = ref(""),
  busy = ref(false);
const repos = ref<Repo[]>([]),
  runs = ref<Run[]>([]),
  now = ref(Date.now()),
  revisions = ref<Record<string, Revision>>({});
const nav = [
  { name: "Overview", icon: LayoutDashboard },
  { name: "Runs", icon: Workflow },
  { name: "Review queue", icon: Inbox },
  { name: "Repositories", icon: FolderGit2 },
];
const page = ref("Overview"),
  selected = ref(""),
  filter = ref(""),
  query = ref(""),
  repo = ref(""),
  modal = ref(""),
  side = ref(false),
  fold = ref(false);
const dialog = ref<HTMLDialogElement>(),
  formRepo = ref(""),
  issue = ref(""),
  formKey = ref("");
const queue = computed(() =>
  runs.value.filter((r) => r.status === "WAITING_APPROVAL"),
);
const groups = computed(() =>
  [...repos.value].sort((a, b) => a.full_name.localeCompare(b.full_name)),
);
const current = computed(() =>
  runs.value.find((r) => r.task_id === selected.value),
);
const recent = computed(() =>
  runs.value.filter(
    (r) =>
      (!repo.value || r.repository_id === repo.value) &&
      (!filter.value || filter.value === r.status) &&
      matches(r),
  ),
);
const today = computed(() =>
  new Date(now.value).toLocaleDateString("en-US", {
    weekday: "long",
    month: "long",
    day: "numeric",
  }),
);
const greeting = computed(
  () =>
    ["Good morning", "Good afternoon", "Good evening"][
      new Date(now.value).getHours() < 12
        ? 0
        : new Date(now.value).getHours() < 17
          ? 1
          : 2
    ],
);
const colors: Record<string, string> = {
  cart: "#7ddcb2",
  eligible: "#c79aff",
  remaining: "#ffb58a",
  area: "#89baff",
  charge: "#fcc977",
  subtotal: "#ed8ca8",
};
const unread = ref(localStorage.getItem("seen") || "");
const notificationKey = computed(() =>
  runs.value.map((r) => r.id + r.version).join(),
);
function matches(r: Run) {
  return (
    r.issue +
    " " +
    r.full_name +
    " #" +
    r.serial_no +
    " " +
    labels[r.status]
  )
    .toLowerCase()
    .includes(query.value.toLowerCase());
}
let refreshing = false,
  watcher: number;
async function refresh() {
  if (refreshing) return;
  refreshing = true;
  try {
    if (!ready.value) await api("session/local", {});
    const me = await api<{ login: string; broker: boolean }>("me").catch(
      async () => {
        await api("session/local", {});
        return api<{ login: string; broker: boolean }>("me");
      },
    );
    user.value = me.login;
    online.value = me.broker;
    const [catalog, history] = await Promise.all([
      api<{ items: Repo[] }>("repositories"),
      api<{ items: Run[] }>("tasks"),
    ]);
    repos.value = catalog.items;
    runs.value = history.items;
    ready.value = true;
    if (!modal.value) error.value = "";
    await Promise.all(
      queue.value.slice(0, 8).map(async (r) => {
        if (!revisions.value[r.id])
          try {
            revisions.value[r.id] = await api<Revision>(
              "runs/" + r.id + "/revisions/" + r.attempt,
            );
          } catch {}
      }),
    );
  } catch (e) {
    error.value = (e as Error).message;
    online.value = false;
    ready.value = false;
    runs.value = [];
    repos.value = [];
    revisions.value = {};
  } finally {
    refreshing = false;
  }
}
function close() {
  dialog.value?.close();
  modal.value = "";
  error.value = "";
  query.value = "";
}
function go(where: string, task = "", repository = "") {
  close();
  side.value = false;
  filter.value = "";
  location.hash = task
    ? "task/" + task
    : repository
      ? "repo/" + repository
      : where.toLowerCase().replaceAll(" ", "-");
  route();
}
function route() {
  const [key, id] = location.hash.slice(1).split("/");
  selected.value = key === "task" ? id : "";
  repo.value = key === "repo" ? id : "";
  page.value =
    selected.value || repo.value
      ? "Runs"
      : nav.find((n) => n.name.toLowerCase().replaceAll(" ", "-") === key)
          ?.name || "Overview";
  query.value = "";
  filter.value = "";
  side.value = false;
  document.title = "Patchwork · " + page.value;
  window.scrollTo(0, 0);
}
function openRun(r: Run) {
  go("Runs", r.task_id);
}
function useRepo(id: string) {
  formRepo.value = id;
  issue.value = repos.value.find((r) => r.id === id)?.suggestion || "";
}
async function open(which: string, id = "") {
  side.value = false;
  query.value = "";
  modal.value = which;
  error.value = "";
  if (which === "New run") {
    formKey.value = crypto.randomUUID();
    useRepo(
      id ||
        repo.value ||
        repos.value.find((r) => r.fixture === "cart")?.id ||
        repos.value[0]?.id,
    );
  }
  if (which === "Activity") {
    unread.value = notificationKey.value;
    localStorage.setItem("seen", unread.value);
  }
  await nextTick();
  dialog.value?.showModal();
  if (which === "Search") dialog.value?.querySelector("input")?.focus();
}
watch([formRepo, issue], () => {
  formKey.value = crypto.randomUUID();
});
async function create() {
  if (busy.value) return;
  busy.value = true;
  try {
    const data = await api<{ task_id: string }>(
      "tasks",
      {
        repository_id: formRepo.value,
        base_ref: repos.value.find((r) => r.id === formRepo.value)
          ?.default_branch,
        issue: issue.value,
      },
      formKey.value,
    );
    await refresh();
    go("Runs", data.task_id);
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    busy.value = false;
  }
}
const interval = ref(localStorage.getItem("refresh") || "10");
function timer() {
  clearInterval(watcher);
  watcher = window.setInterval(
    () => {
      now.value = Date.now();
      if (!document.hidden) refresh();
    },
    Number(interval.value) * 1000,
  );
}
watch(interval, () => {
  localStorage.setItem("refresh", interval.value);
  timer();
});
function shortcut(e: KeyboardEvent) {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    if (!document.querySelector("dialog[open]")) open("Search");
  }
  if (e.key === "Escape") side.value = false;
}
onMounted(() => {
  route();
  refresh();
  timer();
  window.addEventListener("keydown", shortcut);
  window.addEventListener("hashchange", route);
});
onUnmounted(() => {
  clearInterval(watcher);
  window.removeEventListener("keydown", shortcut);
  window.removeEventListener("hashchange", route);
});
</script>
<template>
  <div class="shell" :class="{ fold, side }">
    <button
      v-if="side"
      class="shade"
      aria-label="Close navigation"
      @click="side = false"
    ></button>
    <aside>
      <button class="brand" @click="go('Overview')">
        <img src="/mark.svg" alt="" />Patchwork
      </button>
      <div class="navarea">
        <p class="kicker">Workspace</p>
        <nav>
          <button
            v-for="n in nav"
            :key="n.name"
            :class="{ current: page === n.name && !repo }"
            @click="go(n.name)"
          >
            <component :is="n.icon" />{{ n.name
            }}<small v-if="n.name === 'Review queue' && queue.length">{{
              queue.length
            }}</small>
          </button>
        </nav>
        <div class="repohead">
          <button class="kicker" @click="fold = !fold">
            Repositories <ChevronDown :class="{ flipped: fold }" />
          </button>
        </div>
        <nav v-if="!fold" class="repobar">
          <button
            v-for="r in groups"
            :key="r.id"
            :class="{ current: repo === r.id }"
            @click="go('Runs', '', r.id)"
          >
            <i :style="{ background: colors[r.fixture] }"></i>{{ nameOf(r) }}
          </button>
        </nav>
      </div>
      <nav class="low">
        <button @click="open('System status')">
          <Activity />System status
          <i class="dot end" :class="{ off: !online }"></i>
        </button>
        <button @click="open('Workspace settings')">
          <Settings2 />Settings
        </button>
        <button @click="open('Guide')"><BookOpen />Quick guide</button>
      </nav>
      <button class="profile" @click="open('Workspace settings')">
        <span class="avatar">{{ user[0] }}</span
        ><span>{{ user }}<small>Local workspace</small></span
        ><ChevronRight class="end" />
      </button>
    </aside>
    <div class="work">
      <header>
        <button
          class="icon menu"
          aria-label="Toggle sidebar"
          @click="side = !side"
        >
          <PanelLeft /></button
        ><span class="divider"></span>
        <button class="crumb" @click="go('Overview')">Workspace</button
        ><ChevronRight class="crumbarr" />
        <button class="titlecrumb" @click="go(page)">{{ page }}</button>
        <template v-if="current"
          ><ChevronRight class="crumbarr" /><span class="mono"
            >#{{ current.serial_no }}</span
          ></template
        >
        <div class="actions">
          <button class="search" @click="open('Search')" aria-label="Search">
            <Search /><span>Search</span><kbd><Command /> K</kbd>
          </button>
          <button
            class="icon bell"
            aria-label="Notifications"
            @click="open('Activity')"
          >
            <Bell /><i v-if="unread !== notificationKey" class="dot"></i>
          </button>
          <button class="primary" :disabled="!ready" @click="open('New run')">
            <Plus />New run
          </button>
        </div>
      </header>
      <main>
        <div class="notice" v-if="error && !modal">
          {{ error }} <button @click="refresh()">Retry <RefreshCw /></button>
        </div>
        <div v-if="!ready" class="blank">Connecting to your workspace…</div>
        <Detail
          v-else-if="selected"
          :key="selected"
          :task-id="selected"
          @refresh="refresh"
          @back="go('Runs')"
          @repeat="(id) => open('New run', id)"
        />
        <template v-else>
          <section class="hero" v-if="page === 'Overview'">
            <Landscape />
            <div class="welcome">
              <div class="date"><CalendarDays />{{ today }}</div>
              <h1>{{ greeting }}, {{ user }}<span>.</span></h1>
              <p v-if="queue.length">
                You have
                <strong
                  >{{ queue.length }}
                  {{ queue.length === 1 ? "patch" : "patches" }}</strong
                >
                waiting for review.
              </p>
              <p v-else>Your review queue is clear.</p>
              <button @click="go(queue.length ? 'Review queue' : 'Runs')">
                {{ queue.length ? "Review patches" : "Explore runs"
                }}<ArrowRight />
              </button>
            </div>
          </section>
          <div v-else class="pagehead">
            <div>
              <h1>
                {{ repo ? repos.find((r) => r.id === repo)?.full_name : page }}
              </h1>
              <p>
                {{
                  page === "Review queue"
                    ? "Inspect changes and evidence before deciding."
                    : page === "Repositories"
                      ? "Owned Python fixtures available for local verification."
                      : "Run history and verification outcomes."
                }}
              </p>
            </div>
            <button class="secondary" @click="refresh">
              <RefreshCw />Refresh
            </button>
          </div>
          <Metrics v-if="page === 'Overview'" :runs="runs" />
          <div v-if="page === 'Repositories'" class="repo-grid">
            <article class="panel repocard" v-for="r in groups" :key="r.id">
              <FolderGit2 :style="{ color: colors[r.fixture] }" />
              <h2>{{ r.full_name }}</h2>
              <p>{{ r.suggestion }}</p>
              <div class="meta">
                <GitBranch />{{ r.default_branch }} <span>·</span>
                {{ runs.filter((t) => t.repository_id === r.id).length }} runs
              </div>
              <div class="buttons">
                <button class="secondary" @click="go('Runs', '', r.id)">
                  History</button
                ><button class="primary" @click="open('New run', r.id)">
                  <Plus />New run
                </button>
              </div>
            </article>
          </div>
          <div v-else :class="page === 'Overview' ? 'overview' : 'single'">
            <section v-if="page !== 'Review queue'" class="panel recent">
              <div class="panelhead">
                <h2>{{ page === "Overview" ? "Recent runs" : "All runs" }}</h2>
                <button v-if="page === 'Overview'" @click="go('Runs')">
                  View all <ArrowRight />
                </button>
                <span v-else class="mono">{{ recent.length }} runs</span>
              </div>
              <div v-if="page !== 'Overview'" class="filters">
                <input
                  v-model="query"
                  aria-label="Filter runs"
                  placeholder="Find a run or repository…"
                />
                <select v-model="filter" aria-label="Status">
                  <option value="">All statuses</option>
                  <option v-for="(label, s) in labels" :key="s" :value="s">
                    {{ label }}
                  </option>
                </select>
              </div>
              <div class="row cols">
                <span>Task</span><span>Status</span><span>Started</span><span />
              </div>
              <button
                class="row item"
                v-for="r in recent.slice(0, page === 'Overview' ? 6 : 200)"
                :key="r.id"
                @click="openRun(r)"
              >
                <span class="taskinfo"
                  ><strong>{{ r.issue }}</strong
                  ><small
                    ><b>#{{ r.serial_no }}</b
                    ><i /><GitBranch />{{ nameOf(r) }}</small
                  ></span
                >
                <Status :status="r.status" /><time>{{
                  age(r.created_at, now)
                }}</time
                ><ChevronRight />
              </button>
              <div v-if="!recent.length" class="blank">No matching runs.</div>
            </section>
            <section v-if="page !== 'Runs'" class="panel inbox">
              <div class="panelhead">
                <h2>
                  Review queue <small>{{ queue.length }}</small>
                </h2>
                <button
                  v-if="page === 'Overview'"
                  class="icon"
                  aria-label="Open queue"
                  @click="go('Review queue')"
                >
                  <ArrowUpRight />
                </button>
              </div>
              <div class="cards">
                <button
                  v-for="r in queue.slice(0, page === 'Overview' ? 3 : 200)"
                  :key="r.id"
                  class="reviewcard"
                  @click="openRun(r)"
                >
                  <div class="meta">
                    <GitPullRequest />{{ nameOf(r) }}
                    <span class="mono end">#{{ r.serial_no }}</span>
                  </div>
                  <strong>{{ r.issue }}</strong>
                  <div class="reviewfoot">
                    <template v-if="revisions[r.id]"
                      ><span class="gain"
                        >+{{ changes(revisions[r.id].diff)[0] }}</span
                      ><span class="loss"
                        >−{{ changes(revisions[r.id].diff)[1] }}</span
                      ></template
                    ><span>Attempt {{ r.attempt }}</span
                    ><ArrowRight class="end" />
                  </div>
                </button>
              </div>
              <div v-if="!queue.length" class="blank">
                <Check /> All caught up
              </div>
            </section>
          </div>
        </template>
      </main>
    </div>
    <dialog ref="dialog" @cancel="close" @click.self="close">
      <div class="dialogbody">
        <div class="panelhead">
          <h2>{{ modal }}</h2>
          <button class="icon" aria-label="Close" @click="close"><X /></button>
        </div>
        <p v-if="error" class="notice">{{ error }}</p>
        <form v-if="modal === 'New run'" @submit.prevent="create">
          <label
            >Repository<select
              :value="formRepo"
              @change="useRepo(($event.target as HTMLSelectElement).value)"
            >
              <option v-for="r in groups" :key="r.id" :value="r.id">
                {{ r.full_name }}
              </option>
            </select></label
          >
          <label
            >Task<textarea
              v-model="issue"
              required
              minlength="3"
              maxlength="240"
              rows="3"
            ></textarea>
          </label>
          <p>
            Offline replay uses the selected fixture’s fixed proposals and
            tests. The task describes the run. No live model or GitHub request
            is sent.
          </p>
          <div class="buttons">
            <button type="button" class="secondary" @click="close">
              Cancel</button
            ><button
              class="primary"
              :disabled="busy || issue.trim().length < 3"
            >
              <Zap />{{ busy ? "Queuing…" : "Start run" }}
            </button>
          </div>
        </form>
        <template v-else-if="modal === 'Search' || modal === 'Activity'">
          <input
            v-if="modal === 'Search'"
            v-model="query"
            placeholder="Search tasks, repositories or run IDs"
            aria-label="Search workspace"
          />
          <button
            class="item result"
            v-for="r in runs
              .filter(matches)
              .sort((a, b) => b.updated_at.localeCompare(a.updated_at))"
            :key="r.id"
            @click="openRun(r)"
          >
            <span class="taskinfo"
              ><strong>{{ r.issue }}</strong
              ><small>{{ nameOf(r) }} · #{{ r.serial_no }}</small></span
            ><Status :status="r.status" />
          </button>
          <p v-if="!runs.filter(matches).length">No matching runs.</p></template
        >
        <template v-else-if="modal === 'System status'">
          <div
            v-for="item in [
              { name: 'FastAPI', ok: ready, icon: Server },
              { name: 'PostgreSQL', ok: ready, icon: Database },
              { name: 'Redis broker', ok: online, icon: Layers },
            ]"
            :key="item.name"
            class="health"
          >
            <component :is="item.icon" />{{ item.name
            }}<span class="end">{{
              item.ok ? "Connected" : "Unavailable"
            }}</span>
          </div>
          <p>
            Offline mode · Docker checks use owned Python fixtures. Publishing
            is simulated locally.
          </p></template
        >
        <template v-else-if="modal === 'Workspace settings'"
          ><p>{{ user }} · Local workspace</p>
          <label
            >Refresh overview<select v-model="interval">
              <option v-for="s in ['5', '10', '30', '60']" :value="s" :key="s">
                Every {{ s }} seconds
              </option>
            </select></label
          >
          <p>
            Run details receive live server events. This workspace has no live
            publisher or model access.
          </p></template
        >
        <template v-else
          ><h3>1. Start a run</h3>
          <p>
            Select a repository to replay its reviewed repair scenario in
            isolated Docker checks.
          </p>
          <h3>2. Inspect the evidence</h3>
          <p>
            Open a run to follow its timeline, compare the patch and inspect
            each test attempt. A blocked run cannot be approved.
          </p>
          <h3>3. Decide</h3>
          <p>
            Approve to simulate a draft, reject to close the review or cancel
            before publishing starts. No external pull request will be created.
          </p></template
        >
      </div>
    </dialog>
  </div>
</template>

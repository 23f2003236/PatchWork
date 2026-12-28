<script setup lang="ts">
import { labels } from "./model";
import {
  CircleCheck,
  ScanEye,
  CircleSlash,
  OctagonAlert,
  LoaderCircle,
  Clock3,
} from "@lucide/vue";
defineProps<{ status: string }>();
const icons: Record<string, unknown> = {
  SIMULATED: CircleCheck,
  WAITING_APPROVAL: ScanEye,
  BLOCKED: OctagonAlert,
  FAILED: OctagonAlert,
  REJECTED: CircleSlash,
  CANCELLED: CircleSlash,
  QUEUED: Clock3,
};
</script>
<template>
  <span class="status" :class="status"
    ><component :is="icons[status] || LoaderCircle" :size="13" />{{
      labels[status] || status
    }}</span
  >
</template>

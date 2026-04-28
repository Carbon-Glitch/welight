import type { Contact, Message, ProactiveSnapshot, SessionState } from "../data/mock";

export function derivePresenceSnapshot(input: {
  state: SessionState;
  unreadCount: number;
  proactive: ProactiveSnapshot;
  lastInteractionFit: string;
  messages: Message[];
}): { onlineStatus: string; mood: string } {
  const recentNpcMessage = [...input.messages].reverse().find((message) => message.sender === "npc");
  const recentNpcTime = recentNpcMessage ? parseTodayTime(recentNpcMessage.time) : null;
  const now = Date.now();

  const onlineStatus = (() => {
    if (input.unreadCount > 0 && recentNpcTime !== null && now - recentNpcTime <= 6 * 60 * 1000) {
      return "刚刚找你";
    }
    if (input.proactive.has_pending && (input.state.availability >= 0.42 || input.state.fear_of_loss >= 0.22)) {
      return "等你回";
    }
    if (input.lastInteractionFit === "TRIGGER" || input.state.cortisol >= 0.62) {
      return "神隐";
    }
    if (input.state.availability <= 0.2 || (input.state.cortisol >= 0.48 && input.state.trust <= 0.28)) {
      return "忙碌";
    }
    if (input.state.availability <= 0.32 || input.state.trust <= 0.24) {
      return "潜水";
    }
    if (input.state.dopamine >= 0.58 || (input.state.availability >= 0.54 && input.lastInteractionFit === "GOOD")) {
      return "在线";
    }
    return "离开中";
  })();

  const mood =
    onlineStatus === "刚刚找你"
      ? "📨"
      : input.lastInteractionFit === "GOOD" && input.state.dopamine >= 0.58
        ? "🔥"
        : input.state.cortisol >= 0.6
          ? "🫥"
          : input.state.fear_of_loss >= 0.3
            ? "👀"
            : input.state.oxytocin >= 0.42
              ? "🫶"
              : input.state.serotonin >= 0.55
                ? "🎧"
                : "☁️";

  return { onlineStatus, mood };
}

function parseTodayTime(timeLabel: string): number | null {
  const matched = /^(\d{2}):(\d{2})$/.exec(timeLabel);
  if (!matched) return null;

  const now = new Date();
  now.setHours(Number(matched[1]), Number(matched[2]), 0, 0);
  return now.getTime();
}

export function buildPresenceHint(contact: Contact): string {
  if (contact.onlineStatus === "刚刚找你") {
    return "对方刚主动出现，短时间内更可能继续接话。";
  }
  if (contact.onlineStatus === "等你回") {
    return "对方在等你给回应，关系热度还挂在这轮对话上。";
  }
  if (contact.onlineStatus === "忙碌" || contact.onlineStatus === "神隐") {
    return "当前窗口偏收缩，更适合少量、准确地接话。";
  }
  if (contact.onlineStatus === "在线") {
    return "当前可接近性较高，推进对话更容易得到反馈。";
  }
  return "状态会跟随关系和节奏变化，不是固定展示。";
}

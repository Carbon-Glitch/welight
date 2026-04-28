import { SessionState } from "../data/mock";

export type StateMetricKey =
  | "trust"
  | "value"
  | "availability"
  | "dopamine"
  | "cortisol"
  | "oxytocin"
  | "serotonin"
  | "fear_of_loss";

export type DecodedStateMetric = {
  key: StateMetricKey;
  label: string;
  hint: string;
  value: number;
};

const metricOrder: Array<{ key: StateMetricKey; label: string; hint: string }> = [
  { key: "trust", label: "信任", hint: "对你放下防备的程度" },
  { key: "value", label: "重视度", hint: "你在对方心里的优先级" },
  { key: "availability", label: "可接近性", hint: "当下愿不愿意继续聊" },
  { key: "dopamine", label: "心动感", hint: "这段互动带来的兴奋度" },
  { key: "cortisol", label: "压力值", hint: "当前警惕和紧绷程度" },
  { key: "oxytocin", label: "依恋感", hint: "情绪依附和亲近感" },
  { key: "serotonin", label: "稳定感", hint: "和你相处时的安全稳定" },
  { key: "fear_of_loss", label: "失去焦虑", hint: "害怕你抽离或离开的程度" }
];

export function decodeStateMetrics(state: SessionState): DecodedStateMetric[] {
  return metricOrder.map((metric) => ({
    ...metric,
    value: state[metric.key]
  }));
}

export function buildStateSummary(state: SessionState, contactName: string): {
  headline: string;
  detail: string;
  caution: string;
} {
  const connectionScore = (state.trust + state.value + state.oxytocin) / 3;
  const opennessScore = state.availability + state.dopamine - state.cortisol * 0.65;

  const headline =
    connectionScore >= 0.62
      ? `${contactName} 已经开始把你放进核心互动圈。`
      : connectionScore >= 0.4
        ? `${contactName} 对你有持续兴趣，但还在观察你会不会稳定接住。`
        : `${contactName} 还没真正把你当成可依赖的人，关系仍偏试探。`;

  const detail =
    opennessScore >= 0.45
      ? "现在是比较好推进的一轮，对方愿意接话，也更容易多说一点。"
      : opennessScore >= 0.2
        ? "当前聊天窗口还算稳定，适合延续眼前话题，不适合突然跳转。"
        : "这会儿更像低开放状态，硬追问或强推进会明显掉温。";

  const caution =
    state.cortisol >= 0.6
      ? "压力值偏高，先降压比继续施压更重要。"
      : state.fear_of_loss >= 0.45
        ? "失去焦虑在上升，忽冷忽热会让关系更容易失衡。"
        : state.serotonin >= 0.58
          ? "稳定感不错，持续一致的表达会比戏剧化操作更有效。"
          : "还在建立稳定预期，节奏别忽快忽慢。";

  return { headline, detail, caution };
}

export function formatInteractionFitLabel(fit: string): string {
  if (fit === "GOOD") return "接住了";
  if (fit === "OFF") return "聊偏了";
  if (fit === "TRIGGER") return "踩边界了";
  return "平稳";
}

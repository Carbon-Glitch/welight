import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  Bot,
  Check,
  ChevronRight,
  Copy,
  Database,
  Image as ImageIcon,
  KeyRound,
  Layers,
  Loader2,
  RefreshCw,
  Save,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
} from 'lucide-react';

import {
  fetchAdminDashboard,
  fetchModelConfig,
  updateModelConfig,
} from '../lib/adminApi';
import type { AdminDashboard, ModelConfig } from '../lib/adminApi';

const PROVIDERS = [
  { value: 'doubao', label: 'Doubao', hint: '火山方舟，适合主链路和后台生成' },
  { value: 'openrouter', label: 'OpenRouter', hint: '适合 DeepSeek / Grok 等外部模型' },
  { value: 'minimax', label: 'MiniMax', hint: '适合备用聊天与摘要链路' },
  { value: 'grok', label: 'Grok', hint: '适合图片与部分通用任务' },
];

const DOUBAO_CHAT_MODELS = [
  {
    value: 'doubao-seed-2-0-pro-260215',
    label: 'Doubao Seed 2.0 Pro',
    hint: '高真实感，MD_JSON + Pydantic + thinking medium',
  },
  {
    value: 'doubao-seed-2-0-lite-260428',
    label: 'Doubao Seed 2.0 Lite',
    hint: '低成本低延迟，原生 json_schema，关闭 thinking',
  },
];

const OPENROUTER_CHAT_MODELS = [
  {
    value: 'bytedance-seed/seed-2.0-lite',
    label: 'ByteDance Seed 2.0 Lite',
    hint: 'OpenRouter 原生 json_schema，低延迟实验',
  },
  {
    value: 'deepseek/deepseek-v4-flash',
    label: 'DeepSeek V4 Flash',
    hint: 'OpenRouter 原生 json_schema，低成本主实验',
  },
  {
    value: 'deepseek/deepseek-v4-pro',
    label: 'DeepSeek V4 Pro',
    hint: 'OpenRouter 原生 json_schema，更重质量实验',
  },
];

const BACKEND_MODEL_BY_PROVIDER = {
  doubao: DOUBAO_CHAT_MODELS,
  openrouter: OPENROUTER_CHAT_MODELS,
  minimax: [
    { value: 'MiniMax-M2-Her', label: 'MiniMax M2 Her' },
    { value: 'MiniMax-M2.7', label: 'MiniMax M2.7' },
  ],
  grok: [{ value: 'grok-4.20', label: 'Grok 4.20' }],
};

const MODE_COPY = {
  single: {
    title: '单模型 Agent',
    subtitle: '一个模型同时做策略、角色表达、多气泡编排和工具计划。',
    points: ['读取单模型 context', 'MD_JSON + Pydantic 结构化计划', '不调用军师'],
  },
  dual: {
    title: '双模型链路',
    subtitle: '先由军师生成下一步建议，再由 NPC 角色模型执行。',
    points: ['军师先分析', 'NPC 读取下一步建议', '适合保留角色模型质感'],
  },
};

const PRESETS = [
  {
    id: 'single-doubao',
    name: '单模型 Doubao Pro',
    desc: '测试二合一聊天 agent，适合多气泡和工具计划。',
    patch: {
      chatAgentMode: 'single',
      chatProvider: 'doubao',
      chatModel: 'doubao-seed-2-0-pro-260215',
    },
  },
  {
    id: 'single-doubao-lite',
    name: '单模型 Doubao Lite',
    desc: '低成本聊天实验，使用火山原生 JSON Schema 并关闭 thinking。',
    patch: {
      chatAgentMode: 'single',
      chatProvider: 'doubao',
      chatModel: 'doubao-seed-2-0-lite-260428',
    },
  },
  {
    id: 'single-deepseek',
    name: '单模型 DeepSeek Flash',
    desc: '低成本观察单 agent 策略与结构化输出。',
    patch: {
      chatAgentMode: 'single',
      chatProvider: 'openrouter',
      chatModel: 'deepseek/deepseek-v4-flash',
    },
  },
  {
    id: 'single-deepseek-pro',
    name: '单模型 DeepSeek Pro',
    desc: '更重质量的 OpenRouter 单 agent 实验，保留原生 JSON Schema。',
    patch: {
      chatAgentMode: 'single',
      chatProvider: 'openrouter',
      chatModel: 'deepseek/deepseek-v4-pro',
    },
  },
  {
    id: 'single-seed-lite',
    name: '单模型 Seed Lite',
    desc: '字节 Seed Lite 走 OpenRouter，用于对照火山 Lite 结构化表现。',
    patch: {
      chatAgentMode: 'single',
      chatProvider: 'openrouter',
      chatModel: 'bytedance-seed/seed-2.0-lite',
    },
  },
  {
    id: 'dual-character',
    name: '双模型角色链路',
    desc: '军师 + 豆包角色模型，回到当前默认生产路径。',
    patch: {
      chatAgentMode: 'dual',
      chatProvider: 'doubao',
      chatModel: 'doubao-seed-character-251128',
      summaryProvider: 'openrouter',
      summaryModel: 'deepseek/deepseek-v4-pro',
      backendModel: 'deepseek/deepseek-v4-pro',
    },
  },
] satisfies {
  id: string;
  name: string;
  desc: string;
  patch: Partial<ModelConfig>;
}[];

function StatusPill({ tone, children }: { tone: 'ok' | 'warn' | 'idle'; children: React.ReactNode }) {
  const styles = {
    ok: { background: 'rgba(82,196,26,0.12)', color: '#2F8F1F', border: 'rgba(82,196,26,0.24)' },
    warn: { background: 'rgba(214,90,49,0.12)', color: '#B94A25', border: 'rgba(214,90,49,0.24)' },
    idle: { background: 'rgba(61,61,61,0.08)', color: 'var(--text-secondary)', border: 'rgba(61,61,61,0.12)' },
  }[tone];
  return (
    <span
      className="inline-flex h-7 items-center rounded-full border px-3 text-xs font-medium"
      style={{ background: styles.background, color: styles.color, borderColor: styles.border }}
    >
      {children}
    </span>
  );
}

function FieldShell({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <div className="mb-1.5 flex items-center justify-between gap-3">
        <span className="text-xs font-semibold" style={{ color: 'var(--text-primary)' }}>{label}</span>
        {hint ? <span className="text-[11px]" style={{ color: 'var(--text-muted)' }}>{hint}</span> : null}
      </div>
      {children}
    </label>
  );
}

function ProviderSelect({
  value,
  disabled,
  onChange,
}: {
  value: string;
  disabled?: boolean;
  onChange: (value: string) => void;
}) {
  return (
    <select
      className="h-10 w-full rounded-lg border px-3 text-sm outline-none transition-colors disabled:opacity-50"
      style={{ background: '#FBF8F2', borderColor: 'var(--border-light)', color: 'var(--text-primary)' }}
      value={value}
      disabled={disabled}
      onChange={(event) => onChange(event.target.value)}
    >
      {PROVIDERS.map((provider) => (
        <option key={provider.value} value={provider.value}>
          {provider.label}
        </option>
      ))}
    </select>
  );
}

function ModelInput({
  value,
  disabled,
  onChange,
}: {
  value: string;
  disabled?: boolean;
  onChange: (value: string) => void;
}) {
  return (
    <input
      type="text"
      className="h-10 w-full rounded-lg border px-3 text-sm outline-none transition-colors disabled:opacity-50"
      style={{ background: '#FBF8F2', borderColor: 'var(--border-light)', color: 'var(--text-primary)' }}
      value={value}
      disabled={disabled}
      onChange={(event) => onChange(event.target.value)}
      spellCheck={false}
    />
  );
}

function ModelSelect({
  value,
  disabled,
  options,
  onChange,
}: {
  value: string;
  disabled?: boolean;
  options: { value: string; label: string }[];
  onChange: (value: string) => void;
}) {
  return (
    <select
      className="h-10 w-full rounded-lg border px-3 text-sm outline-none transition-colors disabled:opacity-50"
      style={{ background: '#FBF8F2', borderColor: 'var(--border-light)', color: 'var(--text-primary)' }}
      value={value}
      disabled={disabled}
      onChange={(event) => onChange(event.target.value)}
    >
      {options.map((option) => (
        <option key={option.value} value={option.value}>
          {option.label}
        </option>
      ))}
    </select>
  );
}

function defaultModelForProvider(provider: string): string {
  if (provider === 'doubao') return 'doubao-seed-2-0-pro-260215';
  if (provider === 'openrouter') return 'deepseek/deepseek-v4-pro';
  if (provider === 'minimax') return 'MiniMax-M2-Her';
  if (provider === 'grok') return 'grok-4.20';
  return '';
}

function modelOptionsForProvider(provider: string) {
  return BACKEND_MODEL_BY_PROVIDER[provider as keyof typeof BACKEND_MODEL_BY_PROVIDER];
}

function ModelPanel({
  title,
  icon: Icon,
  provider,
  model,
  providerLocked,
  disabled,
  providerHint,
  modelHint,
  modelOptions,
  onProviderChange,
  onModelChange,
}: {
  title: string;
  icon: React.ElementType;
  provider: string;
  model: string;
  providerLocked?: boolean;
  disabled?: boolean;
  providerHint?: string;
  modelHint?: string;
  modelOptions?: { value: string; label: string; hint?: string }[];
  onProviderChange?: (value: string) => void;
  onModelChange: (value: string) => void;
}) {
  const providerMeta = PROVIDERS.find((item) => item.value === provider);
  const selectedModelOption = modelOptions?.find((item) => item.value === model);
  return (
    <section className="rounded-xl border p-4" style={{ background: 'rgba(255,255,255,0.62)', borderColor: 'var(--border-light)' }}>
      <div className="mb-4 flex items-start justify-between gap-3">
        <div className="flex items-center gap-2">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg" style={{ background: 'rgba(214,90,49,0.10)', color: 'var(--accent)' }}>
            <Icon size={18} />
          </div>
          <div>
            <h2 className="text-sm font-semibold" style={{ color: 'var(--text-primary)' }}>{title}</h2>
            <p className="mt-0.5 text-xs" style={{ color: 'var(--text-muted)' }}>{providerMeta?.hint ?? providerHint}</p>
          </div>
        </div>
      </div>
      <div className="grid gap-3 md:grid-cols-[180px_1fr]">
        <FieldShell label="提供商" hint={providerLocked ? '固定' : undefined}>
          <ProviderSelect
            value={provider}
            disabled={disabled || providerLocked}
            onChange={(value) => onProviderChange?.(value)}
          />
        </FieldShell>
        <FieldShell label="模型名" hint={selectedModelOption?.hint ?? modelHint}>
          {modelOptions?.length ? (
            <ModelSelect value={model} disabled={disabled} options={modelOptions} onChange={onModelChange} />
          ) : (
            <ModelInput value={model} disabled={disabled} onChange={onModelChange} />
          )}
        </FieldShell>
      </div>
    </section>
  );
}

function ApiKeyStatus({ label, value }: { label: string; value?: string }) {
  const configured = Boolean(value);
  return (
    <div className="flex items-center justify-between rounded-lg border px-3 py-2" style={{ background: '#FBF8F2', borderColor: 'var(--border-light)' }}>
      <span className="text-sm" style={{ color: 'var(--text-primary)' }}>{label}</span>
      <span className="text-xs font-medium" style={{ color: configured ? '#2F8F1F' : '#C1432C' }}>
        {configured ? value : '未配置'}
      </span>
    </div>
  );
}

function StatCell({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded-lg border px-3 py-2" style={{ background: '#FBF8F2', borderColor: 'var(--border-light)' }}>
      <div className="text-[11px]" style={{ color: 'var(--text-muted)' }}>{label}</div>
      <div className="mt-1 text-lg font-semibold" style={{ color: 'var(--text-primary)' }}>{value}</div>
    </div>
  );
}

function configSignature(config: ModelConfig | null): string {
  if (!config) return '';
  return JSON.stringify({
    chatAgentMode: config.chatAgentMode,
    chatProvider: config.chatProvider,
    chatModel: config.chatModel,
    summaryProvider: config.summaryProvider,
    summaryModel: config.summaryModel,
    backendModel: config.backendModel,
    imageProvider: config.imageProvider,
    imageModel: config.imageModel,
  });
}

export default function ConsolePage() {
  const [dashboard, setDashboard] = useState<AdminDashboard | null>(null);
  const [modelConfig, setModelConfig] = useState<ModelConfig | null>(null);
  const [lastSavedConfig, setLastSavedConfig] = useState<ModelConfig | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState('');
  const [copied, setCopied] = useState(false);

  const dirty = configSignature(modelConfig) !== configSignature(lastSavedConfig);
  const activeMode = (modelConfig?.chatAgentMode === 'single' ? MODE_COPY.single : MODE_COPY.dual);

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [dashboardData, modelData] = await Promise.all([
        fetchAdminDashboard(),
        fetchModelConfig(),
      ]);
      setDashboard(dashboardData);
      setModelConfig(modelData);
      setLastSavedConfig(modelData);
    } catch {
      setError('控制台数据加载失败，请确认后端服务已启动。');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const timerId = window.setTimeout(() => {
      void loadDashboard();
    }, 0);
    return () => window.clearTimeout(timerId);
  }, [loadDashboard]);

  const updateField = <K extends keyof ModelConfig>(key: K, value: ModelConfig[K]) => {
    setSaved(false);
    setModelConfig((prev) => {
      if (!prev) return prev;
      const next = { ...prev, [key]: value };
      if (key === 'summaryModel') {
        next.backendModel = value as string;
      }
      if (key === 'backendModel') {
        next.summaryModel = value as string;
      }
      return next;
    });
  };

  const applyPreset = (patch: Partial<ModelConfig>) => {
    setSaved(false);
    setModelConfig((prev) => (prev ? { ...prev, ...patch } : prev));
  };

  const handleChatProviderChange = (value: string) => {
    updateField('chatProvider', value);
    if (value === 'doubao') {
      const nextModel = modelConfig?.chatModel === 'doubao-seed-2-0-lite-260428'
        ? 'doubao-seed-2-0-lite-260428'
        : 'doubao-seed-2-0-pro-260215';
      updateField('chatModel', nextModel);
    } else if (value === 'openrouter') {
      const nextModel = OPENROUTER_CHAT_MODELS.some((item) => item.value === modelConfig?.chatModel)
        ? modelConfig?.chatModel || 'deepseek/deepseek-v4-flash'
        : 'deepseek/deepseek-v4-flash';
      updateField('chatModel', nextModel);
    }
  };

  const handleSummaryProviderChange = (value: string) => {
    updateField('summaryProvider', value);
    const options = modelOptionsForProvider(value);
    const currentModel = modelConfig?.summaryModel ?? '';
    const nextModel = options?.some((item) => item.value === currentModel)
      ? currentModel
      : defaultModelForProvider(value);
    if (nextModel) {
      updateField('summaryModel', nextModel);
      updateField('backendModel', nextModel);
    }
  };

  const handleSave = async () => {
    if (!modelConfig) return;
    setSaving(true);
    setSaved(false);
    setError('');
    try {
      const savedConfig = await updateModelConfig({
        chatProvider: modelConfig.chatProvider,
        chatModel: modelConfig.chatModel.trim(),
        chatAgentMode: modelConfig.chatAgentMode,
        summaryProvider: modelConfig.summaryProvider,
        summaryModel: modelConfig.summaryModel.trim(),
        backendModel: modelConfig.backendModel.trim(),
        imageProvider: modelConfig.imageProvider,
        imageModel: modelConfig.imageModel.trim(),
        doubaoApiKey: '',
        xaiApiKey: '',
        minimaxApiKey: '',
        openrouterApiKey: '',
      });
      setModelConfig(savedConfig);
      setLastSavedConfig(savedConfig);
      setSaved(true);
      setTimeout(() => setSaved(false), 2200);
    } catch {
      setError('保存配置失败，请检查模型名或后端状态。');
    } finally {
      setSaving(false);
    }
  };

  const copyConfig = async () => {
    if (!modelConfig) return;
    await navigator.clipboard.writeText(JSON.stringify(modelConfig, null, 2));
    setCopied(true);
    setTimeout(() => setCopied(false), 1600);
  };

  const overview = dashboard?.overview;
  const currentProviderHint = useMemo(
    () => PROVIDERS.find((provider) => provider.value === modelConfig?.chatProvider)?.hint ?? '',
    [modelConfig],
  );
  const currentChatModelOptions = useMemo(() => {
    const options = modelConfig?.chatProvider === 'doubao'
      ? DOUBAO_CHAT_MODELS
      : modelConfig?.chatProvider === 'openrouter'
        ? OPENROUTER_CHAT_MODELS
        : undefined;
    if (!options) return undefined;
    if (!modelConfig?.chatModel || options.some((item) => item.value === modelConfig.chatModel)) {
      return options;
    }
    return [
      ...options,
      { value: modelConfig.chatModel, label: `当前：${modelConfig.chatModel}`, hint: '历史配置，建议切换到上方受支持模型' },
    ];
  }, [modelConfig]);
  const currentBackendModelOptions = useMemo(() => {
    const provider = modelConfig?.summaryProvider ?? 'doubao';
    const options = modelOptionsForProvider(provider);
    if (!options) return undefined;
    if (!modelConfig?.summaryModel || options.some((item) => item.value === modelConfig.summaryModel)) {
      return options;
    }
    return [
      ...options,
      { value: modelConfig.summaryModel, label: `当前：${modelConfig.summaryModel}`, hint: '历史配置，建议切换到上方受支持模型' },
    ];
  }, [modelConfig]);

  return (
    <div className="h-full overflow-y-auto scrollbar-thin" style={{ background: 'var(--bg-chat)' }}>
      <div className="sticky top-0 z-20 border-b px-6 py-4 backdrop-blur-xl" style={{ background: 'rgba(232,226,216,0.88)', borderColor: 'var(--border-light)' }}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <SlidersHorizontal size={18} style={{ color: 'var(--accent)' }} />
              <h1 className="text-xl font-semibold" style={{ color: 'var(--text-primary)' }}>控制台</h1>
              {loading ? <StatusPill tone="idle">加载中</StatusPill> : dirty ? <StatusPill tone="warn">有未保存修改</StatusPill> : <StatusPill tone="ok">已同步</StatusPill>}
            </div>
            <p className="mt-1 text-sm" style={{ color: 'var(--text-secondary)' }}>
              管理聊天链路、模型路由和后台能力。改动只在保存后生效。
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={copyConfig}
              disabled={!modelConfig}
              className="inline-flex h-9 items-center gap-2 rounded-lg border px-3 text-sm transition-colors disabled:opacity-50"
              style={{ background: '#FBF8F2', borderColor: 'var(--border-light)', color: 'var(--text-primary)' }}
            >
              <Copy size={15} />
              {copied ? '已复制' : '复制配置'}
            </button>
            <button
              type="button"
              onClick={loadDashboard}
              disabled={loading || saving}
              className="inline-flex h-9 items-center gap-2 rounded-lg border px-3 text-sm transition-colors disabled:opacity-50"
              style={{ background: '#FBF8F2', borderColor: 'var(--border-light)', color: 'var(--text-primary)' }}
            >
              <RefreshCw size={15} className={loading ? 'animate-spin' : ''} />
              刷新
            </button>
            <button
              type="button"
              onClick={handleSave}
              disabled={saving || loading || !modelConfig || !dirty}
              className="inline-flex h-9 items-center gap-2 rounded-lg px-4 text-sm font-medium transition-colors disabled:opacity-50"
              style={{ background: saved ? '#52C41A' : 'var(--accent)', color: '#fff' }}
            >
              {saving ? <Loader2 size={15} className="animate-spin" /> : saved ? <Check size={15} /> : <Save size={15} />}
              {saving ? '保存中' : saved ? '已保存' : '保存改动'}
            </button>
          </div>
        </div>
        {error ? (
          <div className="mt-3 flex items-center gap-2 rounded-lg px-3 py-2 text-sm" style={{ background: 'rgba(239,68,68,0.10)', color: '#C1432C' }}>
            <AlertCircle size={15} />
            {error}
          </div>
        ) : null}
      </div>

      <main className="grid gap-5 p-6 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="space-y-5">
          <section className="rounded-2xl border p-5" style={{ background: 'rgba(255,255,255,0.62)', borderColor: 'var(--border-light)' }}>
            <div className="mb-4 flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="flex items-center gap-2">
                  <Layers size={18} style={{ color: 'var(--accent)' }} />
                  <h2 className="text-base font-semibold" style={{ color: 'var(--text-primary)' }}>聊天链路</h2>
                </div>
                <p className="mt-1 text-sm" style={{ color: 'var(--text-secondary)' }}>{activeMode.subtitle}</p>
              </div>
              <StatusPill tone={modelConfig?.chatAgentMode === 'single' ? 'warn' : 'ok'}>
                {modelConfig?.chatAgentMode === 'single' ? '单模型实验链路' : '双模型生产链路'}
              </StatusPill>
            </div>

            <div className="grid gap-3 md:grid-cols-2">
              {(['single', 'dual'] as const).map((mode) => {
                const copy = MODE_COPY[mode];
                const active = (modelConfig?.chatAgentMode ?? 'single') === mode;
                return (
                  <button
                    key={mode}
                    type="button"
                    disabled={loading || saving}
                    onClick={() => updateField('chatAgentMode', mode)}
                    className="rounded-xl border p-4 text-left transition-colors disabled:opacity-50"
                    style={{
                      background: active ? 'rgba(214,90,49,0.10)' : '#FBF8F2',
                      borderColor: active ? 'rgba(214,90,49,0.32)' : 'var(--border-light)',
                      color: 'var(--text-primary)',
                    }}
                  >
                    <div className="mb-2 flex items-center justify-between gap-3">
                      <span className="text-sm font-semibold">{copy.title}</span>
                      {active ? <Check size={16} style={{ color: 'var(--accent)' }} /> : <ChevronRight size={16} style={{ color: 'var(--text-muted)' }} />}
                    </div>
                    <p className="mb-3 text-xs leading-relaxed" style={{ color: 'var(--text-secondary)' }}>{copy.subtitle}</p>
                    <div className="flex flex-wrap gap-1.5">
                      {copy.points.map((point) => (
                        <span key={point} className="rounded-full px-2 py-1 text-[11px]" style={{ background: 'rgba(0,0,0,0.05)', color: 'var(--text-secondary)' }}>
                          {point}
                        </span>
                      ))}
                    </div>
                  </button>
                );
              })}
            </div>
          </section>

          <section className="rounded-2xl border p-5" style={{ background: 'rgba(255,255,255,0.62)', borderColor: 'var(--border-light)' }}>
            <div className="mb-4 flex items-center gap-2">
              <Sparkles size={18} style={{ color: 'var(--accent)' }} />
              <div>
                <h2 className="text-base font-semibold" style={{ color: 'var(--text-primary)' }}>快捷方案</h2>
                <p className="mt-1 text-sm" style={{ color: 'var(--text-secondary)' }}>一键切换常用实验组合，保存后生效。</p>
              </div>
            </div>
            <div className="grid gap-3 lg:grid-cols-4">
              {PRESETS.map((preset) => (
                <button
                  key={preset.id}
                  type="button"
                  disabled={loading || saving || !modelConfig}
                  onClick={() => applyPreset(preset.patch)}
                  className="rounded-xl border p-4 text-left transition-colors hover:border-[rgba(214,90,49,0.4)] disabled:opacity-50"
                  style={{ background: '#FBF8F2', borderColor: 'var(--border-light)' }}
                >
                  <div className="text-sm font-semibold" style={{ color: 'var(--text-primary)' }}>{preset.name}</div>
                  <p className="mt-1 text-xs leading-relaxed" style={{ color: 'var(--text-secondary)' }}>{preset.desc}</p>
                </button>
              ))}
            </div>
          </section>

          <div className="space-y-4">
            <ModelPanel
              title="聊天模型"
              icon={Bot}
              provider={modelConfig?.chatProvider || 'doubao'}
              model={modelConfig?.chatModel || ''}
              disabled={loading || saving || !modelConfig}
              providerHint={currentProviderHint}
              modelHint={modelConfig?.chatAgentMode === 'single' ? '单 agent 主模型' : 'NPC 回复模型'}
              modelOptions={currentChatModelOptions}
              onProviderChange={handleChatProviderChange}
              onModelChange={(value) => updateField('chatModel', value)}
            />
            <ModelPanel
              title="后台模型"
              icon={Database}
              provider={modelConfig?.summaryProvider || 'doubao'}
              model={modelConfig?.summaryModel || ''}
              disabled={loading || saving || !modelConfig}
              modelHint="记忆、生成、朋友圈等后台任务"
              modelOptions={currentBackendModelOptions}
              onProviderChange={handleSummaryProviderChange}
              onModelChange={(value) => {
                updateField('summaryModel', value);
                updateField('backendModel', value);
              }}
            />
            <ModelPanel
              title="生图模型"
              icon={ImageIcon}
              provider={modelConfig?.imageProvider || 'grok'}
              model={modelConfig?.imageModel || ''}
              providerLocked
              disabled={loading || saving || !modelConfig}
              modelHint="聊天图、朋友圈图"
              onModelChange={(value) => updateField('imageModel', value)}
            />
          </div>
        </div>

        <aside className="space-y-5">
          <section className="rounded-2xl border p-5" style={{ background: 'rgba(255,255,255,0.62)', borderColor: 'var(--border-light)' }}>
            <div className="mb-4 flex items-center gap-2">
              <ShieldCheck size={18} style={{ color: '#2F8F1F' }} />
              <h2 className="text-base font-semibold" style={{ color: 'var(--text-primary)' }}>当前路由</h2>
            </div>
            <div className="space-y-3 text-sm">
              <div>
                <div className="text-[11px]" style={{ color: 'var(--text-muted)' }}>聊天链路</div>
                <div className="mt-1 font-medium" style={{ color: 'var(--text-primary)' }}>{activeMode.title}</div>
              </div>
              <div>
                <div className="text-[11px]" style={{ color: 'var(--text-muted)' }}>聊天模型</div>
                <div className="mt-1 break-all font-medium" style={{ color: 'var(--text-primary)' }}>{modelConfig?.chatProvider || '-'} / {modelConfig?.chatModel || '-'}</div>
              </div>
              <div>
                <div className="text-[11px]" style={{ color: 'var(--text-muted)' }}>后台模型</div>
                <div className="mt-1 break-all font-medium" style={{ color: 'var(--text-primary)' }}>{modelConfig?.summaryProvider || '-'} / {modelConfig?.backendModel || '-'}</div>
              </div>
            </div>
          </section>

          <section className="rounded-2xl border p-5" style={{ background: 'rgba(255,255,255,0.62)', borderColor: 'var(--border-light)' }}>
            <div className="mb-4 flex items-center gap-2">
              <KeyRound size={18} style={{ color: 'var(--accent)' }} />
              <h2 className="text-base font-semibold" style={{ color: 'var(--text-primary)' }}>API Key</h2>
            </div>
            <div className="space-y-2">
              <ApiKeyStatus label="Doubao" value={modelConfig?.doubaoApiKey} />
              <ApiKeyStatus label="OpenRouter" value={modelConfig?.openrouterApiKey} />
              <ApiKeyStatus label="MiniMax" value={modelConfig?.minimaxApiKey} />
              <ApiKeyStatus label="Grok / xAI" value={modelConfig?.xaiApiKey} />
            </div>
            <p className="mt-3 text-xs leading-relaxed" style={{ color: 'var(--text-muted)' }}>
              已配置的 Key 只显示掩码。留空保存不会覆盖已有 Key。
            </p>
          </section>

          <section className="rounded-2xl border p-5" style={{ background: 'rgba(255,255,255,0.62)', borderColor: 'var(--border-light)' }}>
            <div className="mb-4 flex items-center gap-2">
              <Database size={18} style={{ color: '#5B8DEF' }} />
              <h2 className="text-base font-semibold" style={{ color: 'var(--text-primary)' }}>数据概览</h2>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <StatCell label="NPC" value={overview?.totalNpcs ?? '-'} />
              <StatCell label="生成" value={overview?.generatedNpcs ?? '-'} />
              <StatCell label="解锁" value={overview?.unlockedNpcs ?? '-'} />
              <StatCell label="帖子" value={overview?.totalChannelPosts ?? '-'} />
            </div>
          </section>
        </aside>
      </main>
    </div>
  );
}

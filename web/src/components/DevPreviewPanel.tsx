import { useState, useCallback, useEffect } from 'react';
import { Code, X } from 'lucide-react';
import { fetchChatContextPreview, fetchStrategistContext } from '../lib/chatApi';
import type { StrategistContextPreview } from '../lib/chatApi';

type NpcPreviewData = Awaited<ReturnType<typeof fetchChatContextPreview>>;

interface DevPreviewPanelProps {
  contactId: string;
  open: boolean;
  onClose: () => void;
}

export default function DevPreviewPanel({ contactId, open, onClose }: DevPreviewPanelProps) {
  const [previewData, setPreviewData] = useState<NpcPreviewData>(null);
  const [strategistData, setStrategistData] = useState<StrategistContextPreview | null>(null);
  const [loading, setLoading] = useState(false);
  const [tab, setTab] = useState<'npc' | 'strategist'>('npc');

  // Auto-load NPC preview when opened
  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    const loadPreview = async () => {
      setTab('npc');
      setPreviewData(null);
      setStrategistData(null);
      setLoading(true);
      try {
        const data = await fetchChatContextPreview(contactId);
        if (cancelled) return;
        setPreviewData(data);
        if (data?.chatAgentMode === 'single') {
          setTab('npc');
          setStrategistData(null);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    void loadPreview();
    return () => { cancelled = true; };
  }, [open, contactId]);

  const loadStrategist = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchStrategistContext(contactId);
      setStrategistData(data);
    } finally {
      setLoading(false);
    }
  }, [contactId]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-[150] flex items-center justify-center" style={{ background: 'rgba(0,0,0,0.6)' }} onClick={onClose}>
      <div className="w-[90vw] max-w-3xl max-h-[85vh] rounded-xl flex flex-col overflow-hidden" style={{ background: '#1E1E2E' }} onClick={(e) => e.stopPropagation()}>
        {/* Header */}
        <div className="flex items-center justify-between px-4 py-3 shrink-0" style={{ borderBottom: '1px solid rgba(255,255,255,0.08)' }}>
          <div className="flex items-center gap-3">
            <Code size={16} style={{ color: '#D65A31' }} />
            <span className="text-sm font-semibold" style={{ color: '#E2E8F0' }}>开发者预览</span>
            <div className="flex items-center rounded-lg overflow-hidden" style={{ background: 'rgba(255,255,255,0.08)' }}>
              <button
                onClick={async () => {
                  setTab('npc');
                  if (!previewData) {
                    setLoading(true);
                    try {
                      const data = await fetchChatContextPreview(contactId);
                      setPreviewData(data);
                    } finally {
                      setLoading(false);
                    }
                  }
                }}
                className={`text-xs px-3 py-1 transition-colors ${tab === 'npc' ? 'font-medium' : ''}`}
                style={{ background: tab === 'npc' ? 'rgba(214,90,49,0.3)' : 'transparent', color: tab === 'npc' ? '#fff' : '#94A3B8' }}
                type="button"
              >
                NPC 上下文
              </button>
              {(previewData?.chatAgentMode ?? 'single') !== 'single' && (
                <button
                  onClick={async () => {
                    setTab('strategist');
                    if (!strategistData) {
                      await loadStrategist();
                    }
                  }}
                  className={`text-xs px-3 py-1 transition-colors ${tab === 'strategist' ? 'font-medium' : ''}`}
                  style={{ background: tab === 'strategist' ? 'rgba(214,90,49,0.3)' : 'transparent', color: tab === 'strategist' ? '#fff' : '#94A3B8' }}
                  type="button"
                >
                  军师上下文
                </button>
              )}
            </div>
            {tab === 'npc' && previewData && (
              <span className="text-xs px-2 py-0.5 rounded-full" style={{ background: 'rgba(214,90,49,0.15)', color: '#D65A31' }}>
                {previewData.chatAgentMode === 'single' ? '单模型' : '双模型'} · {previewData.provider} / {previewData.model}
              </span>
            )}
            {tab === 'strategist' && strategistData && (
              <span className="text-xs px-2 py-0.5 rounded-full" style={{ background: 'rgba(59,130,246,0.15)', color: '#60A5FA' }}>
                {strategistData.provider} / {strategistData.model}
              </span>
            )}
          </div>
          <button onClick={onClose} className="w-7 h-7 rounded-lg flex items-center justify-center hover:bg-white/10 transition-colors">
            <X size={16} style={{ color: '#94A3B8' }} />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-4">
          {loading ? (
            <div className="text-sm text-center py-8" style={{ color: '#94A3B8' }}>加载中...</div>
          ) : tab === 'npc' ? (
            !previewData ? (
              <div className="text-sm text-center py-8" style={{ color: '#94A3B8' }}>无法加载上下文</div>
            ) : (
              <div className="flex flex-col gap-4">
                <div>
                  <div className="text-xs font-semibold mb-1.5 uppercase tracking-wide" style={{ color: '#94A3B8' }}>System Prompt</div>
                  <pre className="text-xs p-3 rounded-lg overflow-x-auto whitespace-pre-wrap leading-relaxed" style={{ background: 'rgba(0,0,0,0.3)', color: '#A5B4FC', fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace' }}>
                    {previewData.systemPrompt}
                  </pre>
                </div>
                {previewData.recentMessages.length > 0 && (
                  <div>
                    <div className="text-xs font-semibold mb-1.5 uppercase tracking-wide" style={{ color: '#94A3B8' }}>Recent Messages ({previewData.recentMessages.length})</div>
                    <div className="flex flex-col gap-1.5">
                      {previewData.recentMessages.map((msg, idx) => (
                        <div key={idx} className="text-xs p-2 rounded-lg" style={{ background: msg.role === 'user' ? 'rgba(82,196,26,0.08)' : 'rgba(214,90,49,0.08)' }}>
                          <span className="font-medium" style={{ color: msg.role === 'user' ? '#52C41A' : '#D65A31' }}>{msg.sender_label}</span>
                          <span className="ml-2" style={{ color: '#E2E8F0' }}>{msg.content}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
                {previewData.tools.length > 0 && (
                  <div>
                    <div className="text-xs font-semibold mb-1.5 uppercase tracking-wide" style={{ color: '#94A3B8' }}>
                      {previewData.chatAgentMode === 'single' ? `结构化 Schema，不在文本 Context 中 (${previewData.tools.length})` : `Tools (${previewData.tools.length})`}
                    </div>
                    <div className="flex flex-col gap-1">
                      {previewData.tools.map((tool, idx) => (
                        <div key={idx} className="text-xs p-2 rounded-lg" style={{ background: 'rgba(0,0,0,0.2)' }}>
                          <span className="font-medium" style={{ color: '#FBBF24' }}>{tool.name}</span>
                          <span className="ml-2" style={{ color: '#94A3B8' }}>{tool.description}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
                <div className="text-xs p-2 rounded-lg flex items-center gap-4" style={{ background: 'rgba(0,0,0,0.2)', color: '#94A3B8' }}>
                  <span>System Prompt: {previewData.systemPrompt.length} chars</span>
                  <span>Messages: {previewData.recentMessages.length}</span>
                  <span>Tools: {previewData.tools.length}</span>
                </div>
              </div>
            )
          ) : (
            !strategistData ? (
              <div className="text-sm text-center py-8" style={{ color: '#94A3B8' }}>无法加载军师上下文</div>
            ) : (
              <div className="flex flex-col gap-4">
                <div>
                  <div className="text-xs font-semibold mb-1.5 uppercase tracking-wide" style={{ color: '#94A3B8' }}>System Prompt</div>
                  <pre className="text-xs p-3 rounded-lg overflow-x-auto whitespace-pre-wrap leading-relaxed" style={{ background: 'rgba(0,0,0,0.3)', color: '#A5B4FC', fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace' }}>
                    {strategistData.systemPrompt}
                  </pre>
                </div>
                <div>
                  <div className="text-xs font-semibold mb-1.5 uppercase tracking-wide" style={{ color: '#94A3B8' }}>Rendered Context</div>
                  <pre className="text-xs p-3 rounded-lg overflow-x-auto whitespace-pre-wrap leading-relaxed" style={{ background: 'rgba(0,0,0,0.3)', color: '#A5B4FC', fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace' }}>
                    {strategistData.renderedContext}
                  </pre>
                </div>
                <div>
                  <div className="text-xs font-semibold mb-1.5 uppercase tracking-wide" style={{ color: '#94A3B8' }}>Source Payload</div>
                  <pre className="text-xs p-3 rounded-lg overflow-x-auto whitespace-pre-wrap leading-relaxed" style={{ background: 'rgba(0,0,0,0.24)', color: '#94A3B8', fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace' }}>
                    {JSON.stringify(strategistData.payload, null, 2)}
                  </pre>
                </div>
                <div className="text-xs p-2 rounded-lg flex items-center gap-4" style={{ background: 'rgba(0,0,0,0.2)', color: '#94A3B8' }}>
                  <span>System Prompt: {strategistData.systemPrompt.length} chars</span>
                  <span>Rendered Context: {strategistData.renderedContext.length} chars</span>
                  <span>Payload keys: {Object.keys(strategistData.payload).length}</span>
                </div>
              </div>
            )
          )}
        </div>
      </div>
    </div>
  );
}

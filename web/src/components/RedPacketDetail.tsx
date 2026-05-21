import { useReducer, useEffect, useRef, useCallback } from 'react';
import { X } from 'lucide-react';
import { claimRedPacket } from '../lib/chatApi';

interface RedPacketDetailProps {
  open: boolean;
  amount: number;
  blessing: string;
  senderName: string;
  senderAvatar: string;
  isSenderUser: boolean;
  status: 'unclaimed' | 'claimed';
  npcId?: string;
  messageId?: string;
  onClose: () => void;
  onClaimed: (balanceAfter: number) => void;
}

type DetailStage = 'cover' | 'opening' | 'amount';

type DetailState = {
  stage: DetailStage;
  displayAmount: number;
  error: string;
  claimed: boolean;
};

type DetailAction =
  | { type: 'reset'; claimed: boolean }
  | { type: 'setStage'; stage: DetailStage }
  | { type: 'setDisplayAmount'; amount: number }
  | { type: 'setError'; error: string }
  | { type: 'setClaimed'; claimed: boolean };

function reduceDetailState(state: DetailState, action: DetailAction): DetailState {
  switch (action.type) {
    case 'reset':
      return {
        stage: action.claimed ? 'amount' : 'cover',
        displayAmount: 0,
        error: '',
        claimed: action.claimed,
      };
    case 'setStage':
      return { ...state, stage: action.stage };
    case 'setDisplayAmount':
      return { ...state, displayAmount: action.amount };
    case 'setError':
      return { ...state, error: action.error };
    case 'setClaimed':
      return { ...state, claimed: action.claimed };
    default:
      return state;
  }
}

export default function RedPacketDetail({
  open,
  amount,
  blessing,
  senderName,
  senderAvatar,
  isSenderUser,
  status: initialStatus,
  npcId,
  messageId,
  onClose,
  onClaimed,
}: RedPacketDetailProps) {
  const [state, dispatch] = useReducer(reduceDetailState, {
    stage: initialStatus === 'claimed' ? 'amount' : 'cover',
    displayAmount: 0,
    error: '',
    claimed: initialStatus === 'claimed',
  });
  const animRef = useRef<number | null>(null);
  const settleTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const startAmountAnimation = useCallback(() => {
    if (animRef.current) {
      cancelAnimationFrame(animRef.current);
    }
    dispatch({ type: 'setDisplayAmount', amount: 0 });
    const duration = 600;
    const startTime = performance.now();
    const target = amount;

    const tick = (now: number) => {
      const elapsed = now - startTime;
      const progress = Math.min(elapsed / duration, 1);
      const eased = 1 - Math.pow(1 - progress, 3);
      dispatch({ type: 'setDisplayAmount', amount: target * eased });
      if (progress < 1) {
        animRef.current = requestAnimationFrame(tick);
      }
    };
    animRef.current = requestAnimationFrame(tick);
  }, [amount]);

  useEffect(() => {
    if (!open) {
      return;
    }
    const nextClaimed = initialStatus === 'claimed';
    dispatch({ type: 'reset', claimed: nextClaimed });
    if (nextClaimed) {
      startAmountAnimation();
    }
    return () => {
      if (animRef.current) {
        cancelAnimationFrame(animRef.current);
        animRef.current = null;
      }
      if (settleTimerRef.current) {
        clearTimeout(settleTimerRef.current);
        settleTimerRef.current = null;
      }
    };
  }, [initialStatus, open, startAmountAnimation]);

  const handleOpen = async () => {
    if (state.claimed || state.stage !== 'cover') return;
    dispatch({ type: 'setStage', stage: 'opening' });
    dispatch({ type: 'setError', error: '' });

    if (isSenderUser) {
      // 自己发的红包直接显示金额
      settleTimerRef.current = setTimeout(() => {
        dispatch({ type: 'setClaimed', claimed: true });
        dispatch({ type: 'setStage', stage: 'amount' });
        startAmountAnimation();
      }, 300);
      return;
    }

    try {
      const result = await claimRedPacket(npcId || '', messageId || '');
      dispatch({ type: 'setClaimed', claimed: true });
      onClaimed(result.balanceAfter);
      settleTimerRef.current = setTimeout(() => {
        dispatch({ type: 'setStage', stage: 'amount' });
        startAmountAnimation();
      }, 300);
    } catch (err) {
      dispatch({ type: 'setStage', stage: 'cover' });
      dispatch({ type: 'setError', error: err instanceof Error ? err.message : '领取失败' });
    }
  };

  if (!open) return null;

  const isAmountStage = state.stage === 'amount' || state.claimed;

  return (
    <div
      className="fixed inset-0 z-[200] flex items-center justify-center"
      style={{ background: 'rgba(0,0,0,0.6)' }}
      onClick={onClose}
    >
      <div
        className="relative w-[320px] rounded-2xl overflow-hidden flex flex-col items-center"
        style={{
          background: isAmountStage
            ? 'linear-gradient(180deg, #FA5151 0%, #E04343 60%, #C93636 100%)'
            : 'linear-gradient(180deg, #FA5151 0%, #E04343 60%, #C93636 100%)',
          boxShadow: '0 8px 32px rgba(0,0,0,0.3)',
          animation: 'rpEnter 0.25s ease-out forwards',
        }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Close */}
        <div className="w-full flex justify-end p-3">
          <button
            onClick={onClose}
            className="w-7 h-7 rounded-full flex items-center justify-center hover:bg-white/20 transition-colors"
          >
            <X size={16} color="#fff" />
          </button>
        </div>

        {/* Sender info */}
        <img
          src={senderAvatar}
          alt={senderName}
          className="w-14 h-14 rounded-full object-cover mb-2"
          style={{ border: '2px solid rgba(255,255,255,0.3)' }}
        />
        <div className="text-white text-sm font-medium mb-1">
          {isSenderUser ? '我' : senderName} 的红包
        </div>

        {/* Blessing */}
        <div className="text-white/80 text-xs mb-6 px-6 text-center">
          {blessing}
        </div>

        {isAmountStage ? (
          <>
            {/* Amount display with golden glow */}
            <div className="relative flex items-baseline gap-1 mb-2">
              <span className="text-white text-lg font-bold">¥</span>
              <span className="text-white text-4xl font-bold">
                {state.displayAmount.toFixed(2)}
              </span>
            </div>
            <div className="text-white/60 text-xs mb-8">
              已存入零钱
            </div>
          </>
        ) : (
          <>
            {/* Open button */}
            <button
              onClick={handleOpen}
              className="relative w-20 h-20 rounded-full flex items-center justify-center mb-10"
              style={{
                background: 'radial-gradient(circle, #FFD700 0%, #FFA500 100%)',
                boxShadow: '0 4px 16px rgba(255,165,0,0.4), inset 0 -2px 6px rgba(0,0,0,0.1)',
                animation: 'rpFloat 1.8s ease-in-out infinite',
              }}
            >
              <span className="text-[#B8860B] text-xl font-bold" style={{ textShadow: '0 1px 0 rgba(255,255,255,0.4)' }}>
                开
              </span>
            </button>
            {state.error && (
              <div className="text-white text-xs mb-4 px-4 text-center">{state.error}</div>
            )}
          </>
        )}

        {/* Bottom decorative line */}
        <div className="w-full h-3 opacity-20" style={{
          background: 'linear-gradient(90deg, transparent, rgba(255,255,255,0.4), transparent)'
        }} />
      </div>
    </div>
  );
}

import { useState, useRef, useEffect } from 'react';
import { X } from 'lucide-react';

interface RedPacketSendDialogProps {
  open: boolean;
  balance: number;
  contactName: string;
  onClose: () => void;
  onSend: (amount: number, blessing: string) => void;
}

export function RedPacketSendDialog({
  open,
  balance,
  contactName,
  onClose,
  onSend,
}: RedPacketSendDialogProps) {
  if (!open) return null;

  return (
    <RedPacketSendDialogBody
      balance={balance}
      contactName={contactName}
      onClose={onClose}
      onSend={onSend}
    />
  );
}

export default RedPacketSendDialog;

function RedPacketSendDialogBody({
  balance,
  contactName,
  onClose,
  onSend,
}: Omit<RedPacketSendDialogProps, 'open'>) {
  const [amount, setAmount] = useState('');
  const [blessing, setBlessing] = useState('恭喜发财，大吉大利');
  const [error, setError] = useState('');
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const timerId = window.setTimeout(() => inputRef.current?.focus(), 100);
    return () => window.clearTimeout(timerId);
  }, []);

  const handleSend = () => {
    const num = parseFloat(amount);
    if (isNaN(num) || num <= 0) {
      setError('请输入有效金额');
      return;
    }
    if (num > 200) {
      setError('单个红包金额不能超过200元');
      return;
    }
    if (num > balance) {
      setError('余额不足');
      return;
    }
    onSend(num, blessing || '恭喜发财，大吉大利');
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      handleSend();
    }
  };

  return (
    <div
      className="fixed inset-0 z-[200] flex items-center justify-center"
      style={{ background: 'rgba(0,0,0,0.55)' }}
      onClick={onClose}
    >
      <div
        className="w-[340px] rounded-2xl overflow-hidden flex flex-col"
        style={{ background: '#FFFFFF', boxShadow: '0 8px 32px rgba(0,0,0,0.2)', animation: 'rpEnter 0.25s ease-out forwards' }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div
          className="relative px-5 pt-8 pb-6 text-center"
          style={{ background: 'linear-gradient(180deg, #FA5151 0%, #F05656 100%)' }}
        >
          <button
            onClick={onClose}
            className="absolute top-3 right-3 w-7 h-7 rounded-full flex items-center justify-center hover:bg-white/20 transition-colors"
          >
            <X size={16} color="#fff" />
          </button>
          <div className="text-4xl mb-2">🧧</div>
          <div className="text-white text-sm font-medium opacity-90">
            给 {contactName} 发红包
          </div>
        </div>

        {/* Body */}
        <div className="px-6 py-5 flex flex-col gap-4">
          <div>
            <label className="text-xs font-medium mb-1.5 block" style={{ color: 'var(--text-muted)' }}>
              金额
            </label>
            <div className="flex items-center gap-2 px-3 py-2.5 rounded-xl" style={{ background: '#F5F5F5' }}>
              <span className="text-lg font-bold" style={{ color: '#FA5151' }}>¥</span>
              <input
                ref={inputRef}
                type="number"
                step="0.01"
                min="0.01"
                max="200"
                value={amount}
                onChange={(e) => { setAmount(e.target.value); setError(''); }}
                onKeyDown={handleKeyDown}
                placeholder="0.00"
                className="flex-1 bg-transparent text-lg font-bold outline-none"
                style={{ color: '#333' }}
              />
            </div>
          </div>

          <div>
            <label className="text-xs font-medium mb-1.5 block" style={{ color: 'var(--text-muted)' }}>
              祝福语
            </label>
            <input
              type="text"
              value={blessing}
              onChange={(e) => setBlessing(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="恭喜发财，大吉大利"
              className="w-full px-3 py-2.5 rounded-xl text-sm outline-none"
              style={{ background: '#F5F5F5', color: '#333' }}
            />
          </div>

          {error && (
            <div className="text-xs text-center" style={{ color: '#EF4444' }}>{error}</div>
          )}

          <div className="text-xs text-center" style={{ color: 'var(--text-muted)' }}>
            余额 ¥{balance.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
          </div>

          <button
            onClick={handleSend}
            disabled={!amount || parseFloat(amount) <= 0}
            className="w-full py-3 rounded-xl text-sm font-semibold text-white transition-all hover:opacity-90 disabled:opacity-40 disabled:cursor-not-allowed"
            style={{ background: 'linear-gradient(180deg, #FA5151 0%, #F05656 100%)' }}
          >
            塞钱进红包
          </button>
        </div>
      </div>
    </div>
  );
}

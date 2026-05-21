import { Heart, MessageCircle } from 'lucide-react';

interface Moment {
  id: number;
  content: string;
  images?: string[];
  time: string;
  likes: number;
  comments: number;
}

const momentsData: Moment[] = [
  {
    id: 1,
    content: '今天的风很温柔，想分享给你。海边的日落总是让人心里软软的。',
    images: ['/images/photo-seaside-1.jpg'],
    time: '2小时前',
    likes: 12,
    comments: 3,
  },
  {
    id: 2,
    content: '读完《悉达多》，好像懂了一些以前不懂的事。',
    time: '昨天',
    likes: 8,
    comments: 5,
  },
  {
    id: 3,
    content: '想和你一起去冰岛看极光，列入愿望清单。',
    images: ['/images/photo-seaside-2.jpg', '/images/photo-seaside-3.jpg'],
    time: '3天前',
    likes: 23,
    comments: 7,
  },
];

export default function MomentsFeed() {
  return (
    <div className="space-y-3">
      {momentsData.map((moment) => (
        <div
          key={moment.id}
          className="rounded-xl p-3"
          style={{
            background: 'rgba(255,255,255,0.6)',
            border: '1px solid rgba(0,0,0,0.04)',
          }}
        >
          <p className="text-sm leading-relaxed mb-2" style={{ color: 'var(--text-primary)' }}>
            {moment.content}
          </p>
          {(() => {
            const imgs = moment.images;
            if (!imgs) return null;
            return (
              <div className="flex gap-2 mb-2">
                {imgs.map((img, idx) => (
                  <img
                    key={idx}
                    src={img}
                    alt=""
                    className="rounded-lg object-cover"
                    style={{ width: imgs.length === 1 ? '100%' : 80, height: imgs.length === 1 ? 120 : 80 }}
                  />
                ))}
              </div>
            );
          })()}
          <div className="flex items-center justify-between">
            <span className="text-xs" style={{ color: 'var(--text-muted)' }}>{moment.time}</span>
            <div className="flex items-center gap-3">
              <span className="flex items-center gap-1 text-xs" style={{ color: 'var(--text-muted)' }}>
                <Heart size={12} /> {moment.likes}
              </span>
              <span className="flex items-center gap-1 text-xs" style={{ color: 'var(--text-muted)' }}>
                <MessageCircle size={12} /> {moment.comments}
              </span>
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

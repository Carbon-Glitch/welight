type AvatarBadgeProps = {
  avatarUrl?: string;
  fallback: string;
  alt: string;
  className: string;
};

export function AvatarBadge({ avatarUrl, fallback, alt, className }: AvatarBadgeProps) {
  return (
    <div className={className}>
      {avatarUrl ? <img className="avatar-image" src={avatarUrl} alt={alt} loading="lazy" /> : fallback}
    </div>
  );
}

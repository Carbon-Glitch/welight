import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AvatarBadge } from "./AvatarBadge";
import { getContactAvatar } from "../data/profiles";
import {
  AdminDashboard,
  backfillAdminNpcAvatars,
  fetchAdminDashboard,
  generateAdminNpcs,
  refreshAdminChannelPosts,
  setAdminNpcChannelFrozen
} from "../lib/adminApi";

export function NpcStudioPage() {
  const queryClient = useQueryClient();
  const { data, isLoading } = useQuery({
    queryKey: ["admin-npc-dashboard"],
    queryFn: fetchAdminDashboard
  });

  const generateMutation = useMutation({
    mutationFn: (count: number) => generateAdminNpcs(count),
    onSuccess: syncDashboardState
  });

  const refreshMutation = useMutation({
    mutationFn: () => refreshAdminChannelPosts(),
    onSuccess: (posts) => {
      queryClient.setQueryData(["channel-posts"], posts);
      queryClient.invalidateQueries({ queryKey: ["admin-npc-dashboard"] });
    }
  });

  const backfillAvatarMutation = useMutation({
    mutationFn: () => backfillAdminNpcAvatars(false),
    onSuccess: syncDashboardState
  });

  const freezeMutation = useMutation({
    mutationFn: ({ npcId, frozen }: { npcId: string; frozen: boolean }) => setAdminNpcChannelFrozen(npcId, frozen),
    onSuccess: (row) => {
      queryClient.setQueryData(["admin-npc-dashboard"], (current: AdminDashboard | undefined) => {
        if (!current) return current;
        return {
          ...current,
          overview: {
            ...current.overview,
            frozenChannelNpcs: current.npcs.reduce((count, npc) => {
              if (npc.id === row.id) {
                return count + (row.isChannelFrozen ? 1 : 0);
              }
              return count + (npc.isChannelFrozen ? 1 : 0);
            }, 0)
          },
          npcs: current.npcs.map((npc) => (npc.id === row.id ? row : npc))
        };
      });
      queryClient.invalidateQueries({ queryKey: ["channel-posts"] });
      queryClient.invalidateQueries({ queryKey: ["admin-npc-dashboard"] });
    }
  });

  function syncDashboardState(dashboard: AdminDashboard) {
    queryClient.setQueryData(["admin-npc-dashboard"], dashboard);
    queryClient.setQueryData(["channel-posts"], dashboard.recentPosts);
    queryClient.invalidateQueries({ queryKey: ["contacts"] });
    queryClient.invalidateQueries({ queryKey: ["session"] });
  }

  if (isLoading || !data) {
    return (
      <section className="panel npc-studio-page">
        <div className="panel-heading">
          <div>
            <p className="eyebrow">NPC Studio</p>
            <h2>NPC 管理控制台</h2>
          </div>
        </div>
        <div className="studio-empty">正在加载控制台数据...</div>
      </section>
    );
  }

  return (
    <section className="panel npc-studio-page">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">NPC Studio</p>
          <h2>NPC 管理控制台</h2>
          <p className="panel-subcopy">这里可以手动扩充 NPC 池、刷新朋友圈动态、冻结某个 NPC 的自动发帖。</p>
        </div>
        <div className="studio-action-row">
          <button
            className="ghost-button"
            onClick={() => refreshMutation.mutate()}
            disabled={refreshMutation.isPending}
            type="button"
          >
            {refreshMutation.isPending ? "刷新中..." : "刷新动态"}
          </button>
          <button
            className="ghost-button"
            onClick={() => generateMutation.mutate(1)}
            disabled={generateMutation.isPending}
            type="button"
          >
            +1 NPC
          </button>
          <button
            className="send-button"
            onClick={() => generateMutation.mutate(3)}
            disabled={generateMutation.isPending}
            type="button"
          >
            {generateMutation.isPending ? "生成中..." : "批量生成 3 个"}
          </button>
          <button
            className="ghost-button"
            onClick={() => backfillAvatarMutation.mutate()}
            disabled={backfillAvatarMutation.isPending}
            type="button"
          >
            {backfillAvatarMutation.isPending ? "重生成中..." : "重生成全部真人头像"}
          </button>
        </div>
      </div>

      <div className="studio-overview-grid">
        <OverviewCard label="NPC 总数" value={data.overview.totalNpcs} />
        <OverviewCard label="生成型 NPC" value={data.overview.generatedNpcs} />
        <OverviewCard label="已解锁 NPC" value={data.overview.unlockedNpcs} />
        <OverviewCard label="冻结发帖" value={data.overview.frozenChannelNpcs} />
        <OverviewCard label="当前动态数" value={data.overview.totalChannelPosts} />
      </div>

      <section className="studio-section">
        <div className="studio-section-header">
          <div>
            <p className="eyebrow">Recent Moments</p>
            <h3>最近生成的动态</h3>
          </div>
          <span className="header-chip">{data.recentPosts.length} 条</span>
        </div>
        <div className="studio-post-list">
          {data.recentPosts.map((post) => (
            <article key={post.id} className="studio-post-card">
              <div className="studio-post-meta">
                <strong>{post.author}</strong>
                <span>{post.time}</span>
              </div>
              <p>{post.content}</p>
              {post.contentType === "image" || post.assetEmoji || post.assetLabel ? (
                post.imageUrl ? (
                  <div className={`message-image-card feed-image-card ${post.assetTone || "gentle"} message-photo-card`}>
                    <img
                      className="message-photo"
                      src={post.imageUrl}
                      alt={post.assetLabel || post.imagePrompt || "朋友圈图片"}
                      loading="lazy"
                    />
                    <div className="message-image-meta">
                      <strong>{post.assetLabel || "朋友圈图片"}</strong>
                      <span>{post.time}</span>
                    </div>
                  </div>
                ) : (
                  <div className={`message-image-card feed-image-card ${post.assetTone || "gentle"}`}>
                    <div className="message-image-emoji">{post.assetEmoji || "🖼️"}</div>
                    <div className="message-image-meta">
                      <strong>{post.assetLabel || "朋友圈图片"}</strong>
                      <span>{post.time}</span>
                    </div>
                  </div>
                )
              ) : null}
            </article>
          ))}
        </div>
      </section>

      <section className="studio-section">
        <div className="studio-section-header">
          <div>
            <p className="eyebrow">Roster</p>
            <h3>NPC 名册</h3>
          </div>
          <span className="header-chip">{data.npcs.length} 位</span>
        </div>
        <div className="studio-npc-list">
          {data.npcs.map((npc) => (
            <article key={npc.id} className="studio-npc-card">
              <div className="studio-npc-head">
                <div className="studio-npc-identity">
                  <AvatarBadge
                    className="avatar-badge studio-npc-avatar"
                    avatarUrl={npc.avatarUrl}
                    fallback={getContactAvatar(npc.id, npc.mood)}
                    alt={`${npc.name} 头像`}
                  />
                  <div>
                    <strong>{npc.name}</strong>
                    <p>{npc.role}</p>
                  </div>
                </div>
                <button
                  className={npc.isChannelFrozen ? "ghost-button" : "send-button"}
                  onClick={() => freezeMutation.mutate({ npcId: npc.id, frozen: !npc.isChannelFrozen })}
                  disabled={freezeMutation.isPending}
                  type="button"
                >
                  {npc.isChannelFrozen ? "解除冻结" : "冻结发帖"}
                </button>
              </div>

              <div className="studio-chip-row">
                <span className={npc.isUnlocked ? "unlock-chip unlocked" : "unlock-chip locked"}>
                  {npc.isUnlocked ? "已解锁" : "待解锁"}
                </span>
                <span className={npc.isGenerated ? "unlock-chip unlocked" : "unlock-chip locked"}>
                  {npc.isGenerated ? "系统生成" : "核心角色"}
                </span>
                <span className={npc.isChannelFrozen ? "unlock-chip locked" : "unlock-chip unlocked"}>
                  {npc.isChannelFrozen ? "已冻结动态" : "动态启用中"}
                </span>
              </div>

              <div className="studio-metric-grid">
                <div className="profile-info-item">
                  <span>信任度</span>
                  <strong>{Math.round(npc.trust * 100)}%</strong>
                </div>
                <div className="profile-info-item">
                  <span>动态数</span>
                  <strong>{npc.channelPostCount}</strong>
                </div>
                <div className="profile-info-item">
                  <span>活跃时段</span>
                  <strong>{npc.activeHours}</strong>
                </div>
                <div className="profile-info-item">
                  <span>在线状态</span>
                  <strong>{npc.onlineStatus}</strong>
                </div>
              </div>

              <p className="studio-npc-copy">{npc.channelStyle || npc.preferredStyle}</p>
              <p className="studio-npc-hint">{npc.responseHint}</p>
              {npc.lastMessage ? <p className="studio-npc-last">最近一句：{npc.lastMessage}</p> : null}
            </article>
          ))}
        </div>
      </section>
    </section>
  );
}

function OverviewCard({ label, value }: { label: string; value: number }) {
  return (
    <article className="studio-overview-card">
      <p>{label}</p>
      <strong>{value}</strong>
    </article>
  );
}

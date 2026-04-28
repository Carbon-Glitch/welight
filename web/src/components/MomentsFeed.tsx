import { useMemo } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { getFallbackChannelPosts } from "../data/mock";
import { fetchChannelPosts, greetFromChannelPost, reactToChannelPost } from "../lib/channelApi";

type MomentsFeedProps = {
  scope: "friends" | "all";
};

export function MomentsFeed({ scope }: MomentsFeedProps) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { data: posts = getFallbackChannelPosts() } = useQuery({
    queryKey: ["channel-posts"],
    queryFn: fetchChannelPosts
  });
  const reactionMutation = useMutation({
    mutationFn: ({ postId, emoji }: { postId: string; emoji: string }) => reactToChannelPost(postId, emoji),
    onSuccess: (post) => {
      queryClient.setQueryData(["channel-posts"], (current: ReturnType<typeof getFallbackChannelPosts> = getFallbackChannelPosts()) =>
        current.map((item) => (item.id === post.id ? post : item))
      );
    }
  });
  const greetMutation = useMutation({
    mutationFn: (postId: string) => greetFromChannelPost(postId),
    onSuccess: (result) => {
      queryClient.setQueryData(["channel-posts"], (current: ReturnType<typeof getFallbackChannelPosts> = getFallbackChannelPosts()) =>
        current.map((item) => (item.id === result.post.id ? result.post : item))
      );
      queryClient.invalidateQueries({ queryKey: ["contacts"] });
      navigate(result.redirectTo);
    }
  });

  const filteredPosts = useMemo(
    () => posts.filter((post) => (scope === "friends" ? post.isContactUnlocked : true)),
    [posts, scope]
  );

  const isFriendsScope = scope === "friends";

  return (
    <section className="panel">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">{isFriendsScope ? "Moments" : "Square"}</p>
          <h2>{isFriendsScope ? "好友动态" : "社交广场"}</h2>
          <p className="panel-subcopy">
            {isFriendsScope ? "这里只看你已经认识的好友动态。" : "这里会看到所有社交角色的公开动态。"}
          </p>
        </div>
        <div className="header-chip">{filteredPosts.length} 条</div>
      </div>

      <div className="feed-list">
        {filteredPosts.map((post) => (
          <article key={post.id} className="feed-card">
            <div className="feed-meta">
              <div className="feed-author">
                <span className="avatar-badge">{post.emotion}</span>
                <div>
                  <strong>{post.author}</strong>
                  <p>{post.time}</p>
                </div>
              </div>
              {!isFriendsScope ? (
                <button
                  className="ghost-button"
                  onClick={() => greetMutation.mutate(post.id)}
                  disabled={greetMutation.isPending}
                >
                  {greetMutation.isPending ? "处理中..." : post.greetLabel}
                </button>
              ) : (
                <span className="unlock-chip unlocked">好友动态</span>
              )}
            </div>
            <p className="feed-content">{post.content}</p>
            <div className="feed-status-row">
              <p className="feed-teaser">{post.teaser}</p>
              <span className={post.isContactUnlocked ? "unlock-chip unlocked" : "unlock-chip locked"}>
                {post.isContactUnlocked ? "已建立联系" : "可从这里认识"}
              </span>
            </div>
            <div className="reaction-row">
              {post.reactions.map((reaction) => (
                <button
                  key={`${post.id}-${reaction.emoji}`}
                  className="reaction-pill"
                  onClick={() => reactionMutation.mutate({ postId: post.id, emoji: reaction.emoji })}
                >
                  {reaction.emoji} {reaction.count}
                </button>
              ))}
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}

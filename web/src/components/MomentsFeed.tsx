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
              ) : null}
            </div>
            <p className="feed-content">{post.content}</p>
            {post.contentType === "image" || post.assetEmoji || post.assetLabel ? (
              post.imageUrl ? (
                <div className={`feed-image-frame ${post.assetTone || "gentle"}`}>
                  <img
                    className="feed-photo"
                    src={post.imageUrl}
                    alt={post.assetLabel || post.imagePrompt || "朋友圈图片"}
                    loading="lazy"
                  />
                </div>
              ) : (
                <div className={`feed-image-fallback ${post.assetTone || "gentle"}`}>
                  <div className="message-image-emoji">{post.assetEmoji || "🖼️"}</div>
                </div>
              )
            ) : null}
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

import { Message } from "../data/mock";

export function isImageMessage(message: Message): boolean {
  return message.content_type === "image";
}

export function imageToneClass(message: Message): string {
  const tone = message.asset_tone ?? "default";
  if (tone === "chaotic") return "message-image-card chaotic";
  if (tone === "supportive") return "message-image-card supportive";
  if (tone === "gentle") return "message-image-card gentle";
  if (tone === "steady") return "message-image-card steady";
  if (tone === "electric") return "message-image-card electric";
  if (tone === "moody") return "message-image-card moody";
  return "message-image-card";
}

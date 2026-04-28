import { Contact } from "./mock";

export type ContactProfileDetails = {
  avatar: string;
  tagline: string;
  about: string;
  city: string;
  activeHours: string;
  vibe: string;
  interests: string[];
  boundaries: string[];
  connectionTip: string;
};

export type SelfProfile = {
  avatar: string;
  name: string;
  title: string;
  status: string;
  bio: string;
  location: string;
  interests: string[];
};

const contactProfiles: Record<string, ContactProfileDetails> = {
  chenpi: {
    avatar: "🔥",
    tagline: "嘴上很损，实际上最先来接你情绪的人。",
    about: "大学时期就认识，聊天风格直接、不拐弯，最擅长把你从工作和情绪泥潭里拉出来。",
    city: "上海",
    activeHours: "19:00 - 01:00",
    vibe: "高能量、嘴硬心软",
    interests: ["下班夜宵", "吐槽大会", "球鞋", "即时共情"],
    boundaries: ["讨厌敷衍", "不喜欢反复拉扯", "情绪上头时别跟他讲大道理"],
    connectionTip: "先把真实情绪说出来，比讲逻辑更容易让他接住你。"
  },
  linyue: {
    avatar: "☁️",
    tagline: "会安静记住细节，也会慢慢试探你是否值得继续靠近。",
    about: "关系还在暧昧和观察之间。她不爱被催着表态，但很在意你有没有真的听见她的情绪。",
    city: "杭州",
    activeHours: "20:00 - 23:30",
    vibe: "敏感、细腻、克制",
    interests: ["深夜散步", "小店咖啡", "情绪观察", "旧歌单"],
    boundaries: ["别过度追问", "别急着定义关系", "不要用玩笑掩盖认真"],
    connectionTip: "先共情，再提问题，回应会比直接追问更自然。"
  },
  zhouyuan: {
    avatar: "🎧",
    tagline: "边界感很强，但愿意认真教会你如何站稳脚跟。",
    about: "公司里的前辈型角色。对工作话题更有耐心，讨厌情绪化施压，但会欣赏真诚和分寸感。",
    city: "上海",
    activeHours: "09:00 - 22:00",
    vibe: "冷静、克制、靠谱",
    interests: ["项目复盘", "爵士乐", "效率工具", "职业成长"],
    boundaries: ["不喜欢被催回复", "讨厌越界试探", "工作时不接无效情绪"],
    connectionTip: "带着问题和结论来聊，会比泛泛吐槽更容易得到高质量回应。"
  },
  tangning: {
    avatar: "🎸",
    tagline: "舞台上锋利，私下却只对真正懂她的人打开话匣子。",
    about: "地下乐队主唱，表达欲很强，但只愿意把脆弱交给能听懂作品的人。",
    city: "北京",
    activeHours: "22:00 - 02:00",
    vibe: "锋利、感性、反差感强",
    interests: ["Livehouse", "排练", "歌词创作", "模拟合成器"],
    boundaries: ["别装懂她的作品", "别一上来套近乎", "不喜欢被消费情绪"],
    connectionTip: "从作品、舞台感受和细节观察切入，会更容易进入她的频道。"
  },
  suhe: {
    avatar: "📷",
    tagline: "讲话轻，但会用照片里的阴影看穿你的情绪。",
    about: "摄影社学姐，喜欢通过具体细节理解一个人。越是真实的观察，越能让她愿意继续聊下去。",
    city: "成都",
    activeHours: "21:00 - 00:30",
    vibe: "疏离、温柔、观察力强",
    interests: ["胶片摄影", "展览", "城市散步", "灰调色彩"],
    boundaries: ["不喜欢空泛夸奖", "别打断她的表达", "不接受低质量寒暄"],
    connectionTip: "把你看到的细节说具体，比笼统赞美更能建立连接。"
  }
};

const selfProfile: SelfProfile = {
  avatar: "🙂",
  name: "你",
  title: "EgoSandbox 玩家",
  status: "正在练习更好的关系表达",
  bio: "在这里试着和不同的人建立连接，观察自己的表达如何影响亲密、边界和回应速度。",
  location: "当前会话",
  interests: ["聊天实验", "关系反馈", "情绪识别", "流式对话体验"]
};

export function getContactAvatar(contactId: string, fallbackMood?: string): string {
  return contactProfiles[contactId]?.avatar ?? fallbackMood ?? "🙂";
}

export function getContactProfile(contact: Contact): ContactProfileDetails {
  return (
    contactProfiles[contact.id] ?? {
      avatar: contact.mood || "🙂",
      tagline: `${contact.name} 正在逐步向你开放更多信息。`,
      about: `${contact.name} 的详细资料还在生成中。`,
      city: "未知",
      activeHours: "不固定",
      vibe: "待观察",
      interests: ["继续聊天后解锁"],
      boundaries: ["请尊重对方边界"],
      connectionTip: contact.responseHint
    }
  );
}

export function getSelfProfile(): SelfProfile {
  return selfProfile;
}

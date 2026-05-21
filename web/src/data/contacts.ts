export interface Contact {
  id: string;
  name: string;
  avatar: string;
  status: 'online' | 'offline';
  tag: string;
  tagColor: string;
  lastMessage: string;
  time: string;
  unread: number;
  followingDays: number;
  bio: string;
}

export interface ChatMessage {
  id: string;
  contactId: string;
  sender: 'user' | 'ai';
  content: string;
  type: 'text' | 'image';
  images?: string[];
  time: string;
  read: boolean;
}

export const contacts: Contact[] = [
  {
    id: 'sunian',
    name: '苏念',
    avatar: '/images/avatar-sunian.jpg',
    status: 'online',
    tag: '特别关注',
    tagColor: '#D65A31',
    lastMessage: '今天的风很温柔，想分享给你',
    time: '10:21',
    unread: 2,
    followingDays: 128,
    bio: '真诚可靠，能给她安全感的人',
  },
  {
    id: 'luchen',
    name: '陆沉',
    avatar: '/images/avatar-luchen.jpg',
    status: 'offline',
    tag: '信任建立期',
    tagColor: '#8E8E93',
    lastMessage: '下次一起去老地方。',
    time: '09:48',
    unread: 1,
    followingDays: 86,
    bio: '沉稳内敛，值得信赖的伙伴',
  },
  {
    id: 'linwan',
    name: '林晚',
    avatar: '/images/avatar-linwan.jpg',
    status: 'online',
    tag: '暧昧升温期',
    tagColor: '#FF6B9D',
    lastMessage: '你上次推荐的展览我去看了。',
    time: '09:30',
    unread: 0,
    followingDays: 215,
    bio: '温柔细腻，总能察觉你的情绪变化',
  },
  {
    id: 'zhouxing',
    name: '周行',
    avatar: '/images/avatar-zhouxing.jpg',
    status: 'offline',
    tag: '合作共赢期',
    tagColor: '#3B82F6',
    lastMessage: '方案我放在你邮箱了。',
    time: '昨天',
    unread: 1,
    followingDays: 342,
    bio: '高效务实，最好的合作伙伴',
  },
  {
    id: 'xuzhiyi',
    name: '许知意',
    avatar: '/images/avatar-xuzhiyi.jpg',
    status: 'online',
    tag: '暧昧升温期',
    tagColor: '#FF6B9D',
    lastMessage: '周末有空吗？一起喝杯咖啡。',
    time: '昨天',
    unread: 3,
    followingDays: 67,
    bio: '知性优雅，每一次对话都很舒服',
  },
  {
    id: 'chenyu',
    name: '陈屿',
    avatar: '/images/avatar-chenyu.jpg',
    status: 'offline',
    tag: '初识探索期',
    tagColor: '#A78BFA',
    lastMessage: '海边的风景，记得拍给我看。',
    time: '星期一',
    unread: 0,
    followingDays: 23,
    bio: '文艺自由，对这个世界充满好奇',
  },
  {
    id: 'shenyan',
    name: '沈砚',
    avatar: '/images/avatar-shenyan.jpg',
    status: 'offline',
    tag: '信任建立期',
    tagColor: '#8E8E93',
    lastMessage: '有空聊聊人生理想？',
    time: '星期一',
    unread: 0,
    followingDays: 45,
    bio: '深思熟虑，总能给出独特的见解',
  },
];

export const chatMessages: ChatMessage[] = [
  {
    id: 'm1',
    contactId: 'sunian',
    sender: 'ai',
    content: '今天的风很温柔，想分享给你',
    type: 'text',
    time: '10:21',
    read: true,
  },
  {
    id: 'm2',
    contactId: 'sunian',
    sender: 'user',
    content: '和你分享日常，就是我最喜欢的事。',
    type: 'text',
    time: '10:22',
    read: true,
  },
  {
    id: 'm3',
    contactId: 'sunian',
    sender: 'ai',
    content: '那我们明天一起去看海吧 🌊',
    type: 'text',
    time: '10:23',
    read: true,
  },
  {
    id: 'm4',
    contactId: 'sunian',
    sender: 'ai',
    content: '我拍了很多照片，想留给你',
    type: 'image',
    images: ['/images/photo-seaside-1.jpg', '/images/photo-seaside-2.jpg', '/images/photo-seaside-3.jpg'],
    time: '10:24',
    read: true,
  },
  {
    id: 'm5',
    contactId: 'sunian',
    sender: 'user',
    content: '每一张都很美，尤其是最后一张。',
    type: 'text',
    time: '10:25',
    read: true,
  },
];

export const memories = [
  { id: 1, text: '她喜欢海边和日落', tag: '共同回忆', time: '2周前' },
  { id: 2, text: '她最近在读《悉达多》', tag: '3天前', time: '3天前' },
  { id: 3, text: '她提到想去冰岛看极光', tag: '1周前', time: '1周前' },
  { id: 4, text: '她喜欢喝热拿铁不加糖', tag: '共同回忆', time: '1月前' },
  { id: 5, text: '她养了一只叫年糕的猫', tag: '2周前', time: '2周前' },
  { id: 6, text: '她说过想学习胶片摄影', tag: '1月前', time: '1月前' },
];

export const interests = ['摄影', '独立书店', '海边', '心理学', '展览'];

export const relationshipTraits = ['#细心体贴', '#情绪稳定', '#有共鸣感'];

import { useId } from "react";
import { EXTRA_PALETTES } from "../../cosmeticCatalog.js";
const marks={chess:"♞",general:"✦",mines:"⚑",sudoku:"▦",solitaire:"♠",snake:"〰",2048:"▣",water:"♧",mahjong:"▥",hexa:"⬡",start:"✧",rhythm:"◷",create:"✎",social:"♡",audience:"✦",invite:"↗",groups:"⌂",stickers:"☺",special:"✶"};
const personalMarks={secret_night:"☽",secret_dawn:"☀",secret_tea:"♨",secret_weekend:"♧",secret_hundred:"⌘",secret_circle:"∞",secret_dialogue:"❞",secret_focus:"◎",secret_gallery:"▧",secret_return:"↻",welcome:"✧",avatar:"◉",bio:"✎",cover:"▧",day_1:"☀",day_3:"✿",day_7:"☾",day_14:"❀",day_30:"♡",day_90:"✶",post_first:"❀",post_days:"✎",post_image:"≈",repost:"↗",comment_first:"☾",comment_threads:"ϟ",follow_first:"❧",friend_first:"∞",friend_5:"♨",followers_1:"⌘",followers_10:"ϟ",followers_50:"◈",invite_3:"✦",invite_10:"◇",invite_30:"♛",invite_50:"⟡",group_join:"⌂",group_owner:"♨",sticker_create:"ϟ",sticker_collect:"ϟ",secret_bridge:"☄",secret_creator:"◈",secret_collection:"♛"};
export default function AchievementMedal({item,size=48}){
  const hidden=item.secret&&!item.unlocked&&!item.admin_visible;
  const reward=item.rewards?.[0];
  const palette=EXTRA_PALETTES.find(p=>p.id===reward);
  const theme=Object.entries({sakura:325,cyber:95,atlantis:180,phoenix:24}).find(([id])=>reward?.startsWith(id+"_"));
  const hue=palette?.hue??theme?.[1];
  const id=`medal-${useId().replace(/[^a-zA-Z0-9_-]/g,"")}`;
  return <span className={`achievement-medal rarity-${item.rarity||"unknown"} ${item.unlocked?"earned":""}`} style={{width:size,height:size,...(hue!=null?{color:`light-dark(hsl(${hue} 90% 48%),hsl(${hue} 90% 70%))`}:{})}} aria-hidden="true">
    <svg viewBox="0 0 64 64"><defs><linearGradient id={id} x1="0" y1="0" x2="1" y2="1"><stop stopColor="currentColor"/><stop offset="1" stopColor={hidden?"#17233f":"#5c2ebc"}/></linearGradient></defs>
      <path d="M32 2 57 16v32L32 62 7 48V16Z" fill={`url(#${id})`}/><path d="M32 3 56 17v30L32 61 8 47V17Z" fill="none" stroke="currentColor" strokeWidth="2"/>
      <path d="m32 8 20 12v24L32 56 12 44V20Z" fill="none" stroke="#fff" opacity=".4"/><circle cx="32" cy="32" r="18" fill="#121c3c" fillOpacity=".25" stroke="currentColor"/>
      <text x="32" y="41" textAnchor="middle" fill="white" fontSize="27" fontFamily="system-ui">{hidden?"?":personalMarks[item.code]||marks[item.category]||"✧"}</text><path d="m32 0 3 5-3 5-3-5Z" fill="#fff3ba"/>
    </svg>
  </span>;
}

export const SETS = [
  {id:"artist",name:"Художник"},
  { id:"sakura",name:"Сакура" },{ id:"cyber",name:"Кибер" },
  { id:"atlantis",name:"Атлантида" },{ id:"phoenix",name:"Феникс" },
];
export const FRAME_CODES = ["starter_frame","beta_founder","invite_10","invite_30","invite_50",...SETS.map(s=>`${s.id}_frame`)];
export const NAME_CODES = ["helper_1","helper_2","helper_3","lunar_name",...SETS.map(s=>`${s.id}_name`)];
export const SYMBOLS = {
  artist_badge:{glyph:"✎",name:"Художник"},
  badge_night:{glyph:"☽",name:"Полуночник"},badge_dawn:{glyph:"☀",name:"Навстречу рассвету"},badge_tea:{glyph:"♨",name:"Чайная пауза"},badge_weekend:{glyph:"♧",name:"Выходной автор"},badge_hundred:{glyph:"⌘",name:"Сотая страница"},badge_circle:{glyph:"∞",name:"Большой круг"},badge_dialogue:{glyph:"❞",name:"Длинный разговор"},badge_focus:{glyph:"◎",name:"В фокусе"},badge_gallery:{glyph:"▧",name:"Своя галерея"},badge_return:{glyph:"↻",name:"Знакомая дверь"},
  badge_heart:{glyph:"♥",name:"Сердечко"},
  badge_sparkle:{glyph:"✧",name:"Маленькое сияние"},badge_wave:{glyph:"≈",name:"На волне"},
  badge_pen:{glyph:"✎",name:"Пёрышко"},badge_camera:{glyph:"▣",name:"Видоискатель"},badge_share:{glyph:"↗",name:"Стрелка"},
  badge_chat:{glyph:"⌁",name:"Диалог"},badge_knot:{glyph:"∞",name:"Узелок"},badge_note:{glyph:"♧",name:"Закладка"},
  badge_beta:{glyph:"β",name:"За кулисами"},badge_helper:{glyph:"⚙",name:"Помощник"},
  invite_badge:{glyph:"✦",name:"Своё окружение"},badge_moon:{glyph:"☾",name:"Лунный спутник"},
  badge_leaf:{glyph:"❧",name:"Росток"},badge_bolt:{glyph:"ϟ",name:"Искра творчества"},
  badge_comet:{glyph:"☄",name:"Комета"},badge_prism:{glyph:"◈",name:"Призма"},badge_crown:{glyph:"♛",name:"limited"},
};
export const EXTRA_PALETTES = [
  {id:"palette_artist",label:"Художник",hue:315,motif:"paint",features:"Мазки краски и разноцветные брызги"},
  {id:"palette_rose",label:"Пикми",hue:330,motif:"hearts",features:"Сердечки и бантики"}, {id:"palette_violet",label:"Звёздная ночь",hue:280,motif:"stars",features:"Созвездия и звёздочки"},
  {id:"palette_mint",label:"Облачный бриз",hue:160,motif:"clouds",features:"Облака и пузырьки"}, {id:"palette_amber",label:"limited",limited:true,hue:40,motif:"sun",features:""},
  {id:"palette_coral",label:"Закатный вайб",hue:12,motif:"waves",features:"Волны и искры"}, {id:"palette_forest",label:"Лесная сказка",hue:135,motif:"leaves",features:"Листочки и огоньки"},
];

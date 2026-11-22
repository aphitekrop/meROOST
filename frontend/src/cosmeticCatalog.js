export const SETS = [
  { id:"sakura",name:"Сакура" },{ id:"cyber",name:"Кибер" },
  { id:"atlantis",name:"Атлантида" },{ id:"phoenix",name:"Феникс" },
];
export const FRAME_CODES = ["beta_founder","invite_10","invite_30","invite_50",...SETS.map(s=>`${s.id}_frame`)];
export const NAME_CODES = ["helper_1","helper_2","helper_3","lunar_name",...SETS.map(s=>`${s.id}_name`)];
export const SYMBOLS = {
  invite_badge:{glyph:"✦",name:"Своё окружение"},badge_moon:{glyph:"☾",name:"Лунный спутник"},
  badge_leaf:{glyph:"❧",name:"Росток"},badge_bolt:{glyph:"ϟ",name:"Искра творчества"},
  badge_comet:{glyph:"☄",name:"Комета"},badge_prism:{glyph:"◈",name:"Призма"},badge_crown:{glyph:"♛",name:"Созвездие"},
};
export const EXTRA_PALETTES = [
  {id:"palette_rose",label:"Пикми",hue:330,motif:"hearts",features:"Сердечки и бантики"}, {id:"palette_violet",label:"Звёздная ночь",hue:280,motif:"stars",features:"Созвездия и звёздочки"},
  {id:"palette_mint",label:"Облачный бриз",hue:160,motif:"clouds",features:"Облака и пузырьки"}, {id:"palette_amber",label:"Солнечный день",hue:40,motif:"sun",features:"Солнышки и лучи"},
  {id:"palette_coral",label:"Закатный вайб",hue:12,motif:"waves",features:"Волны и искры"}, {id:"palette_forest",label:"Лесная сказка",hue:135,motif:"leaves",features:"Листочки и огоньки"},
];

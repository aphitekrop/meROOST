export const SETS = [
  { id:"sakura",name:"Сакура" },{ id:"cyber",name:"Кибер" },
  { id:"atlantis",name:"Атлантида" },{ id:"phoenix",name:"Феникс" },
];
export const FRAME_CODES = ["beta_founder","invite_10","invite_30","invite_50",...SETS.map(s=>`${s.id}_frame`)];
export const NAME_CODES = ["helper_1","helper_2","helper_3",...SETS.map(s=>`${s.id}_name`)];
export const SYMBOLS = {
  invite_badge:{glyph:"✦",name:"Своё окружение"},badge_moon:{glyph:"☾",name:"Лунный спутник"},
  badge_leaf:{glyph:"❧",name:"Росток"},badge_bolt:{glyph:"ϟ",name:"Искра творчества"},
  badge_comet:{glyph:"☄",name:"Комета"},badge_prism:{glyph:"◈",name:"Призма"},badge_crown:{glyph:"♛",name:"Созвездие"},
};
export const EXTRA_PALETTES = [
  {id:"palette_rose",label:"Розовый кварц",hue:330}, {id:"palette_violet",label:"Аметист",hue:280},
  {id:"palette_mint",label:"Мята",hue:160}, {id:"palette_amber",label:"Янтарь",hue:40},
  {id:"palette_coral",label:"Коралл",hue:12}, {id:"palette_forest",label:"Изумруд",hue:135},
];

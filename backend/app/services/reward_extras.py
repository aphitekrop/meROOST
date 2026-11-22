"""Additional collectible pieces. Set membership is visual, not a bundled unlock."""
PALETTES = [
    dict(code='palette_rose',name='Пикми',hue=330,motif='hearts',features='Сердечки, бантики и розовые детали интерфейса'),
    dict(code='palette_violet',name='Звёздная ночь',hue=280,motif='stars',features='Созвездия, звёздочки и фиолетовое свечение'),
    dict(code='palette_mint',name='Облачный бриз',hue=160,motif='clouds',features='Облака, пузырьки и воздушные мятные детали'),
    dict(code='palette_amber',name='Солнечный день',hue=40,motif='sun',features='Солнышки, лучи и тёплые золотистые детали'),
    dict(code='palette_coral',name='Закатный вайб',hue=12,motif='waves',features='Волны, искры и коралловые акценты'),
    dict(code='palette_forest',name='Лесная сказка',hue=135,motif='leaves',features='Листочки, ростки и зелёные огоньки'),
]
SETS = [('sakura','Сакура'),('cyber','Кибер'),('atlantis','Атлантида'),('phoenix','Феникс')]
SYMBOLS = [('badge_moon','Лунный спутник','☾'),('badge_leaf','Росток','❧'),('badge_bolt','Искра творчества','ϟ'),
           ('badge_comet','Комета','☄'),('badge_prism','Призма','◈'),('badge_crown','Созвездие','♛')]
# Each main achievement has exactly one tangible extra, including the original rewards.
EXTRA_REWARDS = dict(
    welcome=['palette_rose'],avatar=['palette_violet'],bio=['palette_mint'],cover=['palette_amber'],
    day_1=['palette_coral'],day_3=['palette_forest'],day_14=['sakura_profile','lunar_name'],
    post_first=['sakura_frame'],post_days=['sakura_name'],post_image=['atlantis_profile'],repost=['atlantis_frame'],
    comment_first=['badge_moon'],comment_threads=['cyber_name'],follow_first=['badge_leaf'],friend_first=['atlantis_name'],
    friend_5=['phoenix_name'],followers_1=['cyber_frame'],group_join=['cyber_profile'],group_owner=['phoenix_profile'],
    sticker_create=['phoenix_frame'],sticker_collect=['badge_bolt'],secret_helper=['helper_3'],
    secret_bridge=['badge_comet'],secret_creator=['badge_prism'],secret_collection=['badge_crown'],
)

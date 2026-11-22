"""Additional collectible pieces. Set membership is visual, not a bundled unlock."""
PALETTES = [
    dict(code='palette_rose',name='Розовый кварц',hue=330),
    dict(code='palette_violet',name='Аметист',hue=280),
    dict(code='palette_mint',name='Мята',hue=160),
    dict(code='palette_amber',name='Янтарь',hue=40),
    dict(code='palette_coral',name='Коралл',hue=12),
    dict(code='palette_forest',name='Изумруд',hue=135),
]
SETS = [('sakura','Сакура'),('cyber','Кибер'),('atlantis','Атлантида'),('phoenix','Феникс')]
SYMBOLS = [('badge_moon','Лунный спутник','☾'),('badge_leaf','Росток','❧'),('badge_bolt','Искра творчества','ϟ'),
           ('badge_comet','Комета','☄'),('badge_prism','Призма','◈'),('badge_crown','Созвездие','♛')]
# Each main achievement has exactly one tangible extra, including the original rewards.
EXTRA_REWARDS = dict(
    welcome=['palette_rose'],avatar=['palette_violet'],bio=['palette_mint'],cover=['palette_amber'],
    day_1=['palette_coral'],day_3=['palette_forest'],day_14=['sakura_profile'],
    post_first=['sakura_frame'],post_days=['sakura_name'],post_image=['atlantis_profile'],repost=['atlantis_frame'],
    comment_first=['badge_moon'],comment_threads=['cyber_name'],follow_first=['badge_leaf'],friend_first=['atlantis_name'],
    friend_5=['phoenix_name'],followers_1=['cyber_frame'],group_join=['cyber_profile'],group_owner=['phoenix_profile'],
    sticker_create=['phoenix_frame'],sticker_collect=['badge_bolt'],secret_helper=['helper_3'],
    secret_bridge=['badge_comet'],secret_creator=['badge_prism'],secret_collection=['badge_crown'],
)

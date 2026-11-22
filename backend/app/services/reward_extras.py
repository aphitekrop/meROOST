"""Additional collectible pieces. Set membership is visual, not a bundled unlock."""
PALETTES = [
    dict(code='palette_artist',name='Художник',hue=315,motif='paint',features='Мазки краски и разноцветные брызги'),
    dict(code='palette_rose',name='Пикми',hue=330,motif='hearts',features='Сердечки, бантики и розовые детали интерфейса'),
    dict(code='palette_violet',name='Звёздная ночь',hue=280,motif='stars',features='Созвездия, звёздочки и фиолетовое свечение'),
    dict(code='palette_mint',name='Облачный бриз',hue=160,motif='clouds',features='Облака, пузырьки и воздушные мятные детали'),
    dict(code='palette_amber',name='Солнечный день',hue=40,motif='sun',features='Солнышки, лучи и тёплые золотистые детали'),
    dict(code='palette_coral',name='Закатный вайб',hue=12,motif='waves',features='Волны, искры и коралловые акценты'),
    dict(code='palette_forest',name='Лесная сказка',hue=135,motif='leaves',features='Листочки, ростки и зелёные огоньки'),
]
SETS = [('artist','Художник'),('sakura','Сакура'),('cyber','Кибер'),('atlantis','Атлантида'),('phoenix','Феникс')]
SYMBOLS = [('badge_moon','Лунный спутник','☾'),('badge_leaf','Росток','❧'),('badge_bolt','Искра творчества','ϟ'),
           ('badge_comet','Комета','☄'),('badge_prism','Призма','◈'),('badge_crown','Созвездие','♛')]
# Introductory actions give small symbols; cosmetic pieces require sustained effort.
EXTRA_REWARDS = dict(
    welcome=['starter_frame'],avatar=['badge_leaf'],bio=['badge_moon'],cover=['badge_sparkle'],
    day_1=['badge_wave'],day_3=['palette_mint'],day_7=['palette_forest'],day_14=['palette_coral'],
    day_30=['active_7'],day_90=['active_30','sakura_profile','palette_rose','badge_heart'],
    post_first=['badge_pen'],post_days=['sakura_frame'],post_image=['badge_camera'],repost=['badge_share'],
    comment_first=['badge_chat'],comment_threads=['palette_violet'],follow_first=['badge_bolt'],friend_first=['badge_knot'],
    friend_5=['atlantis_profile'],followers_1=['badge_note'],followers_10=['cyber_profile'],followers_50=['helper_2','sakura_name'],
    invite_3=['active_90','invite_badge'],invite_10=['invite_10'],invite_30=['invite_30'],invite_50=['invite_50'],
    group_join=['badge_prism'],group_owner=['phoenix_profile','atlantis_name'],
    sticker_create=['atlantis_frame'],sticker_collect=['cyber_frame','phoenix_name'],
    secret_beta=['badge_beta'],secret_helper=['badge_helper'],secret_bridge=['lunar_name','badge_comet'],
    secret_creator=['phoenix_frame','helper_1'],secret_collection=['cyber_name'],
)
SYMBOLS.extend([
    ('badge_heart','Сердечко','♥'),('badge_sparkle','Маленькое сияние','✧'),('badge_wave','На волне','≈'),('badge_pen','Пёрышко','✎'),
    ('badge_camera','Видоискатель','▣'),('badge_share','Стрелка','↗'),('badge_chat','Диалог','⌁'),
    ('badge_knot','Узелок','∞'),('badge_note','Закладка','♧'),('badge_beta','За кулисами','β'),('badge_helper','Помощник','⚙'),
])
MANUAL_CODES = ('beta_founder','beta_profile','helper_3','palette_amber','badge_crown')
PINK_REQUIREMENTS = {
    'badge_heart': ('days',90),
    'palette_rose': ('days',90), 'active_30': ('days',90), 'sakura_profile': ('days',90),
    'sakura_frame': ('post_days',30), 'sakura_name': ('followers',300), 'helper_2': ('followers',300),
    'invite_50': ('score',50), 'badge_comet': ('connected_days',90),
}

# Shared symbols and palettes can complement more than one visual set.
FULL_SET_EXTRAS = {
    'first_light': ('badge_crown','palette_amber'),
    'lunar': ('badge_moon','palette_violet'),
    'aurora': ('badge_prism','palette_mint'),
    'pickmi': ('badge_heart','palette_rose'),
    'sakura': ('badge_leaf','palette_rose'),
    'cyber': ('badge_bolt','palette_forest'),
    'atlantis': ('badge_wave','palette_mint'),
    'phoenix': ('badge_comet','palette_coral'),
}

ARTIST_CODES=('artist_frame','artist_profile','artist_name','artist_badge','palette_artist')
FULL_SET_EXTRAS['artist']=('artist_badge','palette_artist')
SYMBOLS.append(('artist_badge','Художник','✎'))
HIDDEN_SYMBOLS=[
 ('badge_night','Полуночник','☽'),('badge_dawn','Навстречу рассвету','☀'),
 ('badge_tea','Чайная пауза','♨'),('badge_weekend','Выходной автор','♧'),
 ('badge_hundred','Сотая страница','⌘'),('badge_circle','Большой круг','∞'),
 ('badge_dialogue','Длинный разговор','❞'),('badge_focus','В фокусе','◎'),
 ('badge_gallery','Своя галерея','▧'),('badge_return','Знакомая дверь','↻'),
]
SYMBOLS.extend(HIDDEN_SYMBOLS)

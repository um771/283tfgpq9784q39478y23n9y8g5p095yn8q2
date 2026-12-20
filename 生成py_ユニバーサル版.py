"""
小説生成プロンプト ジェネレーター（Python版）
SS.html の JavaScript エンジンと同等の出力をする。

構成:
  - キャラ資料は11ファイル（二次創作・超加速・ラボ組・学校組・またんき・フサギコ・ぃょぅ・ツン・渡辺さん・ハイン・でぃ）に分かれる
  - キャラ単位の優先度（29名を毎回シャッフル、所属txtを順次追加）
  - ブロックランダム順モード（shuffleBlocksMode）
  - 視点キャラ固定（fixedHero / group:◯◯）
  - 一人称視点指定レート（firstPersonRate）
  - SlotEngine（スロット辞書×文型フレーム直積合成）
  - SkeletonEngine（物語骨格カード→文章化）
  - 冒頭／終盤フロー指示文
  - キャラテンプレ提示数の制限（charTemplateMin/Max）
  - キャラブロック内シャッフル
  - ダブルヒーローの短縮版無関係宣言
  - 横断接点の11資料対応
  - 資料未提示の人物（名前だけが登場するキャラ）の捏造防止宣言
"""

import re
import random
import unicodedata
import subprocess
import os
import sys
import json
from typing import Any

# ============================================================
# パス自動判定
# ============================================================

def _get_base_dir() -> str:
    candidates = [
        os.path.dirname(os.path.abspath(__file__)),
        os.getcwd(),
        "/home/user/uploads",
        "/home/user",
    ]
    for d in candidates:
        if os.path.exists(os.path.join(d, "SS.txt")) and os.path.exists(os.path.join(d, "マルコフ.txt")):
            return d
    for d in candidates:
        if os.path.exists(os.path.join(d, "SS.txt")):
            return d
    return os.path.dirname(os.path.abspath(__file__))

BASE_DIR = _get_base_dir()
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
os.makedirs(OUTPUT_DIR, exist_ok=True)

# ============================================================
# 設定
# ============================================================

# 資料オンリーモード（0=ランダム / -1=通常 / 2=モード2 / 3=モード3。1は欠番）
SHURYO_ONLY_MODE = 0

USE_MARKOV_MODE = 1
HERO_MODE = -1
USE_LAST_MARKOV_LINE_MODE = 1

# 冒頭/終盤フロー
USE_OPENING_MARKOV_MODE = 1
USE_ENDING_MARKOV_MODE = 1
OPENING_RATE = 50
ENDING_RATE = 50

# 骨格カード
SKELETON_RATE = 10

# キャラテンプレ提示数
CHAR_TEMPLATE_MIN = 12
CHAR_TEMPLATE_MAX = 40

# マルコフ連鎖パラメータ
MARKOV_ORDER = 0  # 揺らぎOFF時に使用。0=ランダム(1〜5) / 1〜5=固定
MARKOV_LINES_MIN = 1
MARKOV_LINES_MAX = 1000
MARKOV_LINES_MAX_SHURYO_MODE = 1000
MARKOV_LINES_HARD_MAX = 1000
MARKOV_FLUCTUATION = 1  # 1=各文で次数1〜4を抽選 / それ以外=指定次数固定

# 文字数指定
CHAR_COUNT_MIN = 20000
CHAR_COUNT_MAX = 20000

MAX_CHAR = 119_000
MAX_RETRY = 50
MAX_OUTER_RETRY = 10

# トーン最大選出数
MAX_TONE_COUNT = 10

# マルコフ1行あたりの文字数制限
MARKOV_SENTENCE_MIN_CHARS = 10
MARKOV_SENTENCE_MAX_CHARS = 500

# 特殊視点レート
SPECIAL_HERO_RATE = 20
DOUBLE_HERO_RATE = 20
NO_HERO_RATE = 20
FIRST_PERSON_RATE = 50

# ブロックランダム順モード（0=OFF / 1=ON）
SHUFFLE_BLOCKS_MODE = 0
MERGE_MARKOV_SOURCES_MODE = 1

# 視点キャラ固定（''=ランダム / キャラ名 / group:◯◯）
FIXED_HERO = ""

# 採用キャラ資料の合計文字数下限（0=チェック無し）
MIN_CHAR_MATERIAL_CHARS = 10000

# ファイルパス
always_files = [
    os.path.join(BASE_DIR, "資料.txt"),
    os.path.join(BASE_DIR, "SS.txt"),
]

nijisousaku_file = os.path.join(BASE_DIR, "二次創作.txt")
choukasoku_file = os.path.join(BASE_DIR, "超加速.txt")
lab_file = os.path.join(BASE_DIR, "ラボ組.txt")
school_file = os.path.join(BASE_DIR, "学校組.txt")
matangi_file = os.path.join(BASE_DIR, "またんき.txt")
fusagiko_file = os.path.join(BASE_DIR, "フサギコ.txt")
iyou_file = os.path.join(BASE_DIR, "ぃょぅ.txt")
tsun_file = os.path.join(BASE_DIR, "ツン.txt")
watanabe_file = os.path.join(BASE_DIR, "渡辺さん.txt")
hain_file = os.path.join(BASE_DIR, "ハイン.txt")
di_file = os.path.join(BASE_DIR, "でぃ.txt")

kyoutsu_file = os.path.join(BASE_DIR, "共通.txt")
chara_template_file = os.path.join(BASE_DIR, "キャラテンプレ.txt")
kinshi_file = os.path.join(BASE_DIR, "禁止.txt")
last_file = os.path.join(BASE_DIR, "最後.txt")
tsuzuki_file = os.path.join(BASE_DIR, "続き.txt")
markov_file = os.path.join(BASE_DIR, "マルコフ.txt")
tachiba_file = os.path.join(BASE_DIR, "立場.txt")
tone_file = os.path.join(BASE_DIR, "トーン.txt")
opening_slot_file = os.path.join(BASE_DIR, "冒頭スロット.txt")
ending_slot_file = os.path.join(BASE_DIR, "終盤スロット.txt")

# ============================================================
# 11資料のキャラ定義
# ============================================================

CHAR_MATERIALS = [
    {"id": "nijisousaku", "label": "二次創作", "file": nijisousaku_file,
     "names": ["兄者", "弟者", "ブーン", "ドクオ", "クー", "シュー", "モララー", "ギコ", "ショボン", "シャキン"]},
    {"id": "choukasoku", "label": "超加速", "file": choukasoku_file,
     "names": ["モナー", "ロマネスク", "しぃ", "つー", "ミセリ", "トソン"]},
    {"id": "lab", "label": "ラボ組", "file": lab_file,
     "names": ["フォックス", "花瓶", "ヒート"]},
    {"id": "school", "label": "学校組", "file": school_file,
     "names": ["デレ", "キュート", "ペニサス"]},
    {"id": "matangi", "label": "またんき", "file": matangi_file, "names": ["またんき"]},
    {"id": "fusagiko", "label": "フサギコ", "file": fusagiko_file, "names": ["フサギコ"]},
    {"id": "iyou", "label": "ぃょぅ", "file": iyou_file, "names": ["ぃょぅ"]},
    {"id": "tsun", "label": "ツン", "file": tsun_file, "names": ["ツン"]},
    {"id": "watanabe", "label": "渡辺さん", "file": watanabe_file, "names": ["渡辺さん"]},
    {"id": "hain", "label": "ハイン", "file": hain_file, "names": ["ハイン"]},
    {"id": "di", "label": "でぃ", "file": di_file, "names": ["でぃ"]},
]

# 複数の資料にまたがるグループ指定（視点キャラ固定の group:◯◯ 用）
# キーはグループ名、値は所属資料IDのリスト。資料IDそのものを group: に渡した場合も有効。
CHAR_GROUPS = {
    "host": ["matangi", "fusagiko", "iyou"],
}


def group_material_ids(key: str) -> list[str]:
    """group: 指定のキーを資料IDのリストへ展開する"""
    if key in CHAR_GROUPS:
        return list(CHAR_GROUPS[key])
    if char_material_by_id(key):
        return [key]
    return []


def group_member_names(key: str) -> list[str]:
    names = []
    for mid in group_material_ids(key):
        m = char_material_by_id(mid)
        if m:
            names.extend(m["names"])
    return names


# キャラ→所属マテリアルの逆引き
def char_material_by_id(mid: str) -> dict | None:
    for m in CHAR_MATERIALS:
        if m["id"] == mid:
            return m
    return None

def char_material_label(mid: str) -> str:
    m = char_material_by_id(mid)
    return m["label"] if m else mid

# キャラ名→所属マテリアルID
def mat_id_for_hero_name(name: str) -> str | None:
    if not name:
        return None
    if name == "ペニサス伊藤":
        name = "ペニサス"
    if name == "都村トソン":
        name = "トソン"
    for m in CHAR_MATERIALS:
        if name in m["names"]:
            return m["id"]
    return None

# ============================================================
# キャラ・ラベルリスト（SS.html の NOVEL_DATA と同一）
# ============================================================

BOON_CHARACTERS = [
    "（　＾ω＾）　ブーン", "('A`)　ドクオ", "川 ﾟ -ﾟ)　クー", "lw´‐ _‐ﾉv　シュー",
    "（ ・∀・）　モララー", "(,,ﾟДﾟ)　ギコ", "(´・ω・`)　ショボン", "(｀･ω･´)　シャキン",
    "（ ´_ゝ`）　兄者", "（´<_` ）　弟者",
]

MONA_CHARACTERS = [
    "（ ´∀｀）　モナー", "（ ФωФ）　ロマネスク", "(*ﾟーﾟ)　しぃ", "(*ﾟ∀ﾟ)　つー",
    "ﾐｾ*ﾟーﾟ)ﾘ　ミセリ", "(ﾟ、ﾟﾄｿﾝ　トソン", "(・∀ ・)　またんき",
]

TANO_CHARACTERS = [
    "ξﾟ⊿ﾟ)ξ　ツン", "从'ー'从　渡辺さん", "ζ(ﾟーﾟ*ζ　デレ", "o川*ﾟーﾟ)o　キュート",
    "('、`*川　ペニサス", "i!iiﾘﾟ ヮﾟﾉﾙ　花瓶", "ﾉﾊﾟ⊿ﾟ)　ヒート", "爪'ー`)y‐　フォックス",
    "从 ﾟ∀从　ハイン", "(#ﾟ;;-ﾟ)　でぃ", "ミ,,ﾟДﾟ彡　フサギコ", "(=ﾟωﾟ)ﾉ　ぃょぅ",
]

def load_special_hero_labels():
    if os.path.exists(tachiba_file):
        with open(tachiba_file, "r", encoding="utf-8") as f:
            labels = [l.strip() for l in f if l.strip() and not l.strip().startswith("#")]
        if labels:
            return labels
    return SPECIAL_HERO_LABELS


def special_hero_labels_for_files(files: dict | None = None) -> list[str]:
    """特殊視点と汎用キャラのラベル候補。入力ファイルを優先し、なければ既存の読込経路へ戻す。"""
    text = (files or {}).get("tachiba")
    if text:
        labels = [line.strip() for line in text.splitlines()
                  if line.strip() and not line.strip().startswith("#")]
        if labels:
            return labels
    return load_special_hero_labels()


SPECIAL_HERO_LABELS = [
    "部外者",
    "門外漢",
    "傍観者",
    "敵",
    "仇敵",
    "よそ者",
    "流れ者",
    "外様",
    "外来者",
    "第三者",
    "中立者",
    "訪問者",
    "招かれざる客",
    "刺客",
    "暗殺者",
    "追跡者",
    "一般人",
    "素人",
    "不審者",
    "謎の人物",
    "侵入者",
    "通りすがり",
    "迷い込んだ人間",
    "新参者",
    "異邦人",
    "スパイ",
    "逃亡者",
    "目撃者",
    "邪魔者",
    "挑戦者",
    "放浪者",
    "風来坊",
    "はぐれ者",
    "旅人",
    "亡命者",
    "放逐者",
    "難民",
    "越境者",
    "密航者",
    "移住者",
    "裏切り者",
    "内通者",
    "二重スパイ",
    "反逆者",
    "異端者",
    "異分子",
    "革命者",
    "監視者",
    "番人",
    "哨兵",
    "見届け人",
    "斥候",
    "探索者",
    "使者",
    "密使",
    "伝令",
    "諜報員",
    "守護者",
    "用心棒",
    "盾役",
    "守衛",
    "狙撃者",
    "狩人",
    "賞金稼ぎ",
    "執行者",
    "復讐者",
    "黒幕",
    "扇動者",
    "仕掛け人",
    "傭兵",
    "仕事人",
    "代理人",
    "依頼者",
    "雇い主",
    "囮",
    "身代わり",
    "影武者",
    "捨て駒",
    "囚人",
    "人質",
    "犠牲者",
    "被害者",
    "生贄",
    "殉死者",
    "巻き添え",
    "帰還者",
    "生還者",
    "居候",
    "寄生者",
    "厄介者",
    "便乗者",
    "隠者",
    "引きこもり",
    "孤立者",
    "孤高の者",
    "はみ出し者",
    "征服者",
    "略奪者",
    "支配者",
    "独裁者",
    "暴君",
    "密告者",
    "証言者",
    "潜入者",
    "成りすまし",
    "先駆者",
    "開拓者",
    "先鋒",
    "切り込み隊長",
    "後継者",
    "後見人",
    "従者",
    "腹心",
    "共闘者",
    "協力者",
    "共犯者",
    "援軍",
    "味方",
    "庇護者",
    "野次馬",
    "高みの見物",
    "対岸の者",
    "群衆",
    "裁定者",
    "粛清者",
    "案内者",
    "預言者",
    "占い師",
    "立会人",
    "保証人",
    "異端",
    "追われる者",
    "指名手配者",
    "遊撃者",
    "一匹狼",
    "フリーランス",
    "無頼者",
    "アウトロー",
    "横取り者",
    "火事場泥棒",
    "漁夫の利を得る者",
    "生存者",
    "最後の1人",
    "好敵手",
    "宿敵",
    "捜索者",
    "探偵",
    "脅威",
    "疫病神",
    "死神",
    "貧乏神",
    "執着する救済者",
    "恩を着せる奴",
    "庇護欲を刺激する奴",
    "勝手に弟子を名乗る奴",
    "過去の被害者",
    "救いを求めすぎる奴",
    "見捨てられ恐怖症",
    "束縛する保護者",
    "理解者を自称する奴",
    "英雄視する奴",
    "競争心むき出しの同業者",
    "格下扱いしてくる先達",
    "追い越されを恐れる先輩",
    "マウント取りたがる奴",
    "噂を信じた奴",
    "勘違いストーカー",
    "好意を押し付ける奴",
    "断れない関係を作る奴",
    "無自覚な加害者",
    "家族ごっこを求める奴",
    "生体情報収集班",
    "治安維持特殊部隊",
    "勢力図作成者",
    "情報売買組織",
    "機密流出屋",
    "後始末専門業者",
    "スカウト担当",
    "能力者オークション主催者",
    "人身売買組織",
    "実験体調達業者",
    "保険金目当ての依頼者",
    "報酬未払いの雇い主",
    "使い捨て前提の発注者",
    "付与失敗者",
    "神経癒着の被害者",
    "自己付与に失敗した原初能力者",
    "付与能力のみの原初",
    "付与を乱用する原初",
    "上位互換能力者",
    "下位互換に追い詰められた奴",
    "相性最悪の能力者",
    "能力無効化持ち",
    "制約を突く能力者",
    "天敵能力の保持者",
    "能力付与ブローカー",
    "付与痕跡鑑定士",
    "原初能力者判別屋",
    "能力者狩りの専門班",
    "保護したがる奴",
    "連れ帰ろうとする奴",
    "真実を暴こうとする奴",
    "才能を見出したがる奴",
    "鍛え直そうとする奴",
    "暴走する支援者",
    "利害が一致しただけの仲間",
    "いつか裏切る前提の協力者",
    "借りを作らせる奴",
    "秘密を握った奴",
    "口止め屋",
    "リーク癖のある奴",
    "界隈クラッシャー",
    "派閥対立を煽る奴",
    "無自覚な密告者",
    "記録魔",
    "目撃者として現れ続ける奴",
    "模倣犯",
    "噂を広める奴",
    "過去を掘り返す奴",
    "比較してくる奴",
    "試す奴",
    "代理戦争の駒",
    "囮として送られた奴",
    "見せしめ対象",
    "スケープゴート候補",
    "実力行使を辞さない交渉者",
    "断れない依頼者",
    "返済を迫る債権者",
    "契約違反を突く奴",
    "前例を作りたがる奴",
    "手柄を横取りする奴",
    "責任を押し付ける奴",
    "付与の途中離脱者",
    "人違いの襲撃者",
    "身体偽装の被験者",
    "原初売り",
    "能力奪取の狂信者",
    "付与の目撃者",
    "眠らせ屋",
    "相性狙いの策士",
    "弱点屋",
    "似た能力の持ち主",
    "付与主",
    "死に際の原初",
    "反能力者",
    "無関係な取引先",
    "能力犯罪の遺族",
    "国外からの拉致屋",
    "身内の処分役",
    "抑止力崩し",
    "現場の平警官",
    "非能力者の自警団",
    "使い捨ての仲介屋",
    "遺品回収屋",
    "元の世界の記憶持ち",
    "空白の調査員",
    "脱走検体の回収屋",
    "機密持ち出しの研究員",
    "能力喪失の目撃者",
    "借金持ちの実行犯",
    "溝のできた元友人",
    "かつての恩人",
    "裏切り前提の案内役",
    "切り捨て寸前の古参",
    "弱みを握られた能力者",
    "二重売りの情報屋",
    "託された生き残り",
    "潜伏中の待機要員",
    "付与されたばかりの素人",
    "付与を断り続けている奴",
    "二度目の付与をねだる奴",
    "原初を探している奴",
    "原初と気づかれていない奴",
    "能力を隠して生きている奴",
    "能力が使いづらすぎる奴",
    "制約が重すぎる能力持ち",
    "代償でボロボロな奴",
    "発動条件が面倒な奴",
    "条件を満たせない能力持ち",
    "能力を日常使いする奴",
    "能力の使い方を勘違いしてる奴",
    "まだ能力に名前がない奴",
    "能力が弱すぎて舐められてる奴",
    "能力のせいで仕事がない奴",
    "非能力者に負けた能力持ち",
    "能力なしでも強い一般人",
    "能力に頼り切ってる奴",
    "能力を失った元・能力持ち",
    "眠らないように必死な奴",
    "神経の痛みを抱えたままの奴",
    "付与の後遺症を隠してる奴",
    "原初の血縁を疑われてる奴",
    "誰かに能力を与えたい原初",
    "誰にも与えないと決めた原初",
    "数合わせで付与された奴",
    "実験半分で付与された奴",
    "身体特徴で能力を当てられる奴",
    "能力の相性がバレて逃げてる奴",
    "自分の能力を嫌ってる奴",
    "能力を自慢したがる奴",
    "能力を金に換えてる奴",
    "能力の練習場所がない奴",
    "深夜だけ能力を使う奴",
    "上納金を払えない末端",
    "組の金を抜いた奴",
    "ボスの座を狙ってる奴",
    "次期幹部候補",
    "左遷された元幹部",
    "組織の汚れ仕事担当",
    "帳簿を握ってる経理",
    "逃走経路を手配する奴",
    "偽造書類を作る奴",
    "死体処理の下請け",
    "見張り台をサボる奴",
    "買い叩かれる情報屋",
    "ガセネタを掴まされた奴",
    "口約束を破られた奴",
    "報酬を中抜きしてる奴",
    "敵組織と繋がってる内通役",
    "両天秤にかけてる奴",
    "勝ち馬に乗り換えたい奴",
    "組織を抜けたい古株",
    "足抜けを追う側",
    "新入りをいじめる古参",
    "新人に抜かれそうな中堅",
    "上の命令を勝手に曲げる奴",
    "現場を仕切りたがる奴",
    "手柄だけ持っていく上司",
    "失敗を部下に擦りつける奴",
    "取引現場の運転手",
    "闇医者",
    "闇の武器屋",
    "揉め事の始末屋",
    "借金のカタに働かされてる奴",
    "保釈金を出してもらった奴",
    "警察と裏で繋がってる奴",
    "組織の看板を勝手に使う奴",
    "解散寸前のチームの残り",
    "同じ職場の同僚",
    "無能な上司",
    "優秀すぎる部下",
    "辞めたいのに辞められない店員",
    "深夜コンビニのバイト",
    "常連客",
    "クレーマー",
    "隣の部屋の住人",
    "同じアパートの大家",
    "家賃を滞納してる奴",
    "昔のクラスメイト",
    "同じ部活の後輩",
    "面倒見のいい先輩",
    "嫌われ者の生徒会長",
    "やる気のない担任",
    "保健室の常連",
    "親戚筋",
    "疎遠だった兄弟",
    "出来のいい兄姉",
    "問題児の弟妹",
    "過保護な親",
    "家に帰れない奴",
    "元カレ・元カノ",
    "昔振った相手",
    "昔振られた相手",
    "片思い中の奴",
    "幼馴染",
    "同じ病院の通院仲間",
    "バイト先の店長",
    "取引先の担当者",
    "下請けの社長",
    "近所の顔見知り",
    "お節介な隣人",
    "昔の教え子",
    "かつての恩師",
    "研究施設の掃除担当",
    "施設の警備バイト",
    "実験台にされた奴",
    "脱走してきた被検体",
    "逃げた研究員",
    "予算を切られた研究者",
    "倫理観が壊れてる所長",
    "記録を改ざんしてる担当",
    "昔の記憶が抜けてる奴",
    "存在しない記憶を持ってる奴",
    "日付の感覚がズレてる奴",
    "昨日までの世界を知らない奴",
    "街の違和感に気づいた奴",
    "見覚えのない建物を見つけた奴",
    "行方不明だった奴",
    "死んだはずの知り合い",
    "別人の戸籍で生きてる奴",
    "偽名を使い分けてる奴",
    "監視カメラの死角を知る奴",
    "通信を盗聴してる奴",
    "追われてるのに呑気な奴",
    "逃げ場を潰された奴",
    "隠れ家をバレた奴",
    "合流地点を間違えた奴",
    "連絡が途絶えた連絡役",
    "荷物を運ぶだけの運び屋",
    "中身を知らずに運んでる奴",
    "開けてはいけない箱を持ってる奴",
    "封鎖区域に取り残された奴",
    "停電したビルに閉じ込められた奴",
    "現場に遅れて着いた奴",
    "一番乗りしてしまった奴",
    "足跡を消し忘れた奴",
    "変装が雑すぎる奴",
    "名前を覚えられてない奴",
    "ただの巻き込まれ",
    "運が悪すぎる奴",
    "タイミングが最悪な奴",
    "席を外してる間に事件が起きた奴",
    "電話に出ただけの奴",
    "落とし物を拾っただけの奴",
    "似た服を着てただけの奴",
    "名前が似てたせいで狙われた奴",
    "黒幕だと勘違いされてる雑魚",
    "最強だと誤解されてるハッタリ屋",
    "本当は弱いのに恐れられてる奴",
    "味方だと思われてる敵",
    "敵だと思われてる味方",
    "悪人面なだけの善人",
    "善人面したクズ",
    "空気を読めない奴",
    "冗談が通じない奴",
    "嘘が下手すぎる奴",
    "すぐ顔に出る奴",
    "秘密を守れない奴",
    "おだてに弱すぎる奴",
    "金に釣られやすい奴",
    "脅しに屈しやすい奴",
    "逆にキレる被害者",
    "人質なのに態度がデカい奴",
    "誘拐した相手を持て余してる奴",
    "暗殺しに来て返り討ちにあった奴",
    "罠に自分で引っかかった奴",
    "助けた相手から逆恨みされる奴",
    "恩を仇で返された奴",
    "貧乏くじばかり引く奴",
    "いつも尻拭いさせられる奴",
    "自分だけ助かろうとする奴",
    "逃げ遅れた奴",
    "言い出しっぺなのに逃げる奴",
    "同じ孤児院の出身",
    "昔の同居人",
    "同じ下宿の住人",
    "同じネット掲示板の住人",
    "顔を知らないネッ友",
    "昔つるんでた悪友",
    "同じ道場・塾の出身",
    "同じ部隊の元仲間",
    "昔同じチームだった奴",
    "解散したグループの元メンバー",
    "同じ師匠の別の弟子",
    "代わりの後任",
    "お下がりを使ってる奴",
    "同じあだ名で呼ばれてた奴",
    "昔の被害者の家族",
    "昔の加害者の家族",
    "同じ事故の生き残り",
    "同じ事件の元容疑者",
    "昔助けた子供",
    "昔見捨てた仲間",
    "同じ店で働いてた元バイト",
    "同じアパートの元住人",
    "実家の近所の幼馴染",
    "昔借りた金を返してない奴",
    "昔貸した金を返してほしい奴",
    "同じ病室だった奴",
    "同じ施設から逃げた仲間",
    "名前だけ知ってる有名人",
    "一方的にライバル視してる奴",
    "勝手にファンを名乗る奴",
    "アンチだったのに会ってしまった奴",
    "昔のファン",
    "同じ秘密基地を使ってた奴",
    "同じ学校の問題児",
    "引き継ぎで押し付けられた担当",
]

BUGAI_CHARACTERS = BOON_CHARACTERS + MONA_CHARACTERS + TANO_CHARACTERS + [
    "( ﾟ∀ﾟ)o彡゜　ジョルジュ長岡", "(-＿-)　ヒッキー", "/ ,' 3　荒巻スカルチノフ",
    "<ヽ｀∀´>　ニダー", "川д川　貞子", "＼(^o^)／　人生オワタ", "(,,＾Д＾)　タカラ",
    "m9（＾Д＾)　プギャー", "＊(＊'')＊　ヘリカル沢近", "(＊'ω' ＊)　ちんぽっぽ",
]


# ============================================================
# ファイル読み込みヘルパー
# ============================================================

def safe_read(filepath: str) -> str | None:
    try:
        with open(filepath, "r", encoding="utf-8") as fp:
            return fp.read()
    except FileNotFoundError:
        print(f"⚠ ファイルが見つかりません: {filepath}", file=sys.stderr)
        return None
    except Exception as e:
        print(f"⚠ 読み込みエラー: {filepath} ({e})", file=sys.stderr)
        return None


# ============================================================
# ユーティリティ
# ============================================================

def num_or(v, fallback):
    """未設定・不正値のときは既定値へフォールバック"""
    if v is None or v == "":
        return fallback
    try:
        n = float(v)
    except (ValueError, TypeError):
        return fallback
    return max(0, min(100, n))


def int_or(v, fallback):
    if v is None or v == "":
        return fallback
    try:
        return max(1, int(v))
    except (ValueError, TypeError):
        return fallback


def enforce_char_count_width(char_min: int, char_max: int) -> int:
    """文字数行（文字数は X~Y 文字）の幅の下限を確保する。

    幅（Y−X）は上限Yの1/10以上でなければならない。幅が上限の1/10に満たないときは、
    上限を (X×10)/9 の切り上げへ置き換えて幅を確保する。置き換えた上限は、設定された
    文字数上限（CHAR_COUNT_MAX）を超えてよい。
    """
    if (char_max - char_min) * 10 >= char_max:
        return char_max
    return (char_min * 10 + 8) // 9


def norm_aa(s: str) -> str:
    """AA照合用の正規化"""
    if not s:
        return ""
    z = "（）［］｛｝＜＞｜"
    h = "()[]{}<>|"
    for a, b in zip(z, h):
        s = s.replace(a, b)
    return re.sub(r"[\s\u3000]", "", s)


# ============================================================
# SlotEngine（スロット辞書×文型フレーム直積合成）
# ============================================================

def _slot_parse_entry(line: str) -> dict:
    tokens = line.split()
    text_parts = []
    tags = []
    mutex = {}
    started = False
    for t in tokens:
        if not t:
            continue
        if t[0] in ("@", "^"):
            started = True
        if not started:
            text_parts.append(t)
            continue
        if t[0] == "@":
            tags.append(t[1:])
        elif t[0] == "^":
            kv = t[1:].split("=", 1)
            if len(kv) == 2:
                mutex[kv[0]] = kv[1]
    return {"text": " ".join(text_parts), "tags": tags, "mutex": mutex}


def _slot_parse_frame(line: str) -> list:
    parts = []
    last = 0
    for m in re.finditer(r"\{([^{}]+)\}", line):
        if m.start() > last:
            parts.append({"lit": line[last:m.start()]})
        spec = m.group(1)
        opt = False
        if spec.endswith("?"):
            opt = True
            spec = spec[:-1]
        segs = spec.split("@")
        name = segs.pop(0)
        need = segs
        segs2 = name.split("!")
        name = segs2[0]
        deny = segs2[1:]
        parts.append({"slot": name, "optional": opt, "need": need, "deny": deny})
        last = m.end()
    if last < len(line):
        parts.append({"lit": line[last:]})
    return parts


def slot_parse_dict(text: str) -> dict:
    lines = text.replace("\ufeff", "").splitlines()
    d = {"slots": {}, "slotOrder": [], "frames": [], "prefix": "", "suffix": ""}
    mode = None
    cur_slot = None
    frame_weight = 1
    for line in lines:
        line = line.strip()
        if not line or line[0] == ";" or line.startswith("//"):
            continue
        g = re.match(r"^#(PREFIX|SUFFIX)\s*(.*)$", line)
        if g:
            if g.group(1) == "PREFIX":
                d["prefix"] = g.group(2)
            else:
                d["suffix"] = g.group(2)
            mode = None
            continue
        h = re.match(r"^#(SLOT|FRAME|WEIGHT)\s*(.*)$", line)
        if h:
            if h.group(1) == "SLOT":
                toks = h.group(2).split()
                name = toks.pop(0) if toks else f"slot{len(d['slots'])}"
                if name not in d["slots"]:
                    d["slots"][name] = []
                    d["slotOrder"].append(name)
                cur_slot = name
                mode = "slot"
            elif h.group(1) == "FRAME":
                mode = "frame"
                frame_weight = 1
                wt = re.search(r"@重み(\d+)", h.group(2) or "")
                if wt:
                    frame_weight = max(1, int(wt.group(1)))
            elif h.group(1) == "WEIGHT":
                frame_weight = max(1, int(h.group(2) or "1"))
            continue
        if mode == "slot" and cur_slot:
            e = _slot_parse_entry(line)
            if e["text"]:
                d["slots"][cur_slot].append(e)
        elif mode == "frame":
            parts = _slot_parse_frame(line)
            d["frames"].append({"parts": parts, "weight": frame_weight, "src": line})
    return d


def _slot_entry_has_tag(e: dict, tag: str) -> bool:
    return tag in e["tags"]


def _slot_candidates(slot_dict: dict, ref: dict) -> list:
    pool = slot_dict["slots"].get(ref["slot"], [])
    if not pool:
        return []
    if not ref["need"] and not ref["deny"]:
        return pool
    out = []
    for e in pool:
        ok = True
        for t in ref["need"]:
            if not _slot_entry_has_tag(e, t):
                ok = False
                break
        if ok:
            for t in ref["deny"]:
                if _slot_entry_has_tag(e, t):
                    ok = False
                    break
        if ok:
            out.append(e)
    return out


def _slot_mutex_conflict(picked: list) -> bool:
    seen = {}
    for e in picked:
        for k, v in e.get("mutex", {}).items():
            if k in seen and seen[k] != v:
                return True
            seen[k] = v
    return False


def _slot_overlap_conflict(picked: list) -> bool:
    for i in range(len(picked)):
        for j in range(i + 1, len(picked)):
            a, b = picked[i]["text"], picked[j]["text"]
            if len(a) < 2 or len(b) < 2:
                continue
            if a in b or b in a:
                return True
    return False


def _slot_particle_conflict(body: str) -> bool:
    return bool(re.search(r"[でにへをごが][でにへをごが]", body)) or "、、" in body or bool(re.search(r"[、。][、。]", body))


def _slot_repeat_conflict(body: str, n: int = 5) -> bool:
    chars = list(body)
    if len(chars) < n * 2:
        return False
    seen = set()
    for i in range(len(chars) - n + 1):
        g = "".join(chars[i:i + n])
        if g in seen:
            return True
        seen.add(g)
    return False


def slot_generate(slot_dict: dict, opt: dict) -> str:
    tries = opt.get("tries", 200)
    min_chars = opt.get("minChars", 18)
    max_chars = opt.get("maxChars", 160)
    prefix = opt.get("prefix", slot_dict.get("prefix", ""))
    suffix = opt.get("suffix", slot_dict.get("suffix", ""))
    recent = opt.get("recent", set())
    if not slot_dict["frames"]:
        return ""
    for _ in range(tries):
        # Weighted frame selection
        total = sum(f["weight"] for f in slot_dict["frames"])
        r = random.random() * total
        frame = slot_dict["frames"][-1]
        for f in slot_dict["frames"]:
            r -= f["weight"]
            if r <= 0:
                frame = f
                break
        # Assemble
        out = ""
        picked = []
        ok = True
        for p in frame["parts"]:
            if "lit" in p:
                out += p["lit"]
                continue
            cands = _slot_candidates(slot_dict, p)
            if not cands:
                if p["optional"]:
                    continue
                ok = False
                break
            e = random.choice(cands)
            picked.append(e)
            out += e["text"]
        if not ok:
            continue
        if _slot_mutex_conflict(picked):
            continue
        if _slot_overlap_conflict(picked):
            continue
        body = re.sub(r"\s+", "", out)
        if _slot_particle_conflict(body):
            continue
        if _slot_repeat_conflict(body, 5):
            continue
        if len(body) < min_chars or len(body) > max_chars:
            continue
        if body in recent:
            continue
        recent.add(body)
        return prefix + body + suffix
    return ""


def slot_generate_flow(slot_dict: dict, opt: dict) -> str:
    """スロット辞書から1行生成（verbatim対応）"""
    verbatim_rate = opt.get("verbatimRate", 0)
    corpus_lines = opt.get("corpusLines", [])
    if verbatim_rate > 0 and corpus_lines and random.random() * 100 < verbatim_rate:
        recent = opt.get("recent", set())
        for _ in range(40):
            l = random.choice(corpus_lines)
            if l and l not in recent:
                recent.add(l)
                return l
        if corpus_lines:
            return random.choice(corpus_lines)
    return slot_generate(slot_dict, opt)


# ============================================================
# SkeletonEngine（物語骨格カード→文章化）
# ============================================================

def _skel_consume_control(token: str, meta: dict) -> bool:
    wm = re.match(r"^重み(\d+)$", token)
    if wm:
        meta["weight"] = max(1, int(wm.group(1)))
        return True
    # 文=値 / 句=値 … その軸値をそのまま固定文字列として展開する
    if len(token) > 2 and token[0] in ("文", "句") and token[1] == "=":
        meta["forms"]["__lit"] = True
        return True
    # 文{…} / 句{…} … 軸値の文章化テンプレート（軸値そのものは表示されない）
    #   文{…} = 述語を含む文、句{…} = 述語を含まない名詞句。
    #   フレーム側の {#軸名} は、テンプレートがあればそれを、無ければ軸値の文字列を返す。
    #   同じ種類のテンプレートを複数書くと先頭から試し、語彙が引けたものを使う。
    if len(token) > 3 and token[0] in ("文", "句") and token[1] == "{" and token[-1] == "}":
        kind = token[0]
        meta["forms"].setdefault(kind, []).append(_skel_parse_template_body(token[2:-1]))
        return True
    if token[0] == "^":
        kv = token[1:].split("=", 1)
        if len(kv) == 2:
            meta["mutex"][kv[0]] = kv[1]
        return True
    if token[0] == "!":
        kv = token[1:].split("=", 1)
        if len(kv) == 2:
            meta["conds"].append({"key": kv[0], "vals": kv[1].split("|"), "deny": True})
        return True
    if token[0] == "@":
        body = token[1:]
        eq = body.find("=")
        if eq != -1:
            meta["conds"].append({"key": body[:eq], "vals": body[eq + 1:].split("|"), "deny": False})
        else:
            meta["tags"].append(body)
        return True
    return False


def _skel_new_meta() -> dict:
    return {"conds": [], "tags": [], "mutex": {}, "weight": 1, "forms": {}}


def _skel_parse_entry_line(line: str) -> dict:
    tokens = line.split()
    meta = _skel_new_meta()
    texts = []
    for t in tokens:
        if not t:
            continue
        if not _skel_consume_control(t, meta):
            texts.append(t)
    meta["text"] = " ".join(texts).strip()
    return meta


def _skel_make_part(spec: str) -> dict:
    """{ … } の中身（スロット指定）を1つの部品にする"""
    opt = False
    kind = None
    eq = spec.find("=")
    if eq != -1 and spec.startswith("#"):
        kv = spec[eq + 1:]
        if kv in ("文", "句"):
            kind = kv
            spec = spec[:eq]
    if spec.endswith("?"):
        opt = True
        spec = spec[:-1]
    segs = spec.split("@")
    name = segs.pop(0)
    need = segs
    segs2 = name.split("!")
    name = segs2[0]
    deny = segs2[1:]
    return {"slot": name, "optional": opt, "need": need, "deny": deny, "kind": kind}


def _skel_parse_template_body(body: str) -> list:
    """軸値テンプレート（文{…}／句{…}）の中身。部品は + で区切る。
       波括弧を隣接させて書くと外側の括弧と取り違えるため、区切りを + にしている。
       = で始めるとその後ろはそのまま出す固定文字列になる。"""
    parts = []
    for x in str(body).split("+"):
        if not x:
            parts.append({"lit": ""})
            continue
        if x[0] == "{" and x[-1] == "}" and len(x) > 2:
            parts.append(_skel_make_part(x[1:-1]))
            continue
        if x[0] == "#":
            parts.append(_skel_make_part(x))
            continue
        if x[0] == "=":
            parts.append({"lit": x[1:]})
            continue
        parts.append(_skel_make_part(x))
    return parts


def _skel_parse_frame_body(line: str) -> list:
    """フレーム本体。{ … } を1文字ずつ走査して切り出す。"""
    parts = []
    buf = ""
    i = 0
    while i < len(line):
        c = line[i]
        if c != "{":
            buf += c
            i += 1
            continue
        j = i + 1
        spec = ""
        while j < len(line) and line[j] != "}":
            spec += line[j]
            j += 1
        if j >= len(line):
            buf += c
            i += 1
            continue
        if buf:
            parts.append({"lit": buf})
            buf = ""
        parts.append(_skel_make_part(spec))
        i = j + 1
    if buf:
        parts.append({"lit": buf})
    return parts


def _skel_parse_frame_line(line: str) -> dict:
    tokens = line.split()
    meta = _skel_new_meta()
    i = 0
    for i, t in enumerate(tokens):
        if not t:
            continue
        if not _skel_consume_control(t, meta):
            break
    else:
        i = len(tokens)
    meta["body"] = " ".join(tokens[i:]).strip()
    meta["parts"] = _skel_parse_frame_body(meta["body"]) if meta["body"] else []
    return meta


def skel_parse_dict(text: str) -> dict:
    lines = text.replace("\ufeff", "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    d = {"axes": {}, "axisOrder": [], "slots": {}, "slotOrder": [], "frames": [], "prefix": "", "suffix": "", "keys": []}
    mode = None
    cur = None
    for line in lines:
        line = line.strip()
        if not line or line[0] == ";" or line.startswith("//"):
            continue
        g = re.match(r"^#(PREFIX|SUFFIX)\s*(.*)$", line)
        if g:
            if g.group(1) == "PREFIX":
                d["prefix"] = g.group(2)
            else:
                d["suffix"] = g.group(2)
            mode = None
            continue
        kk = re.match(r"^#KEY\s+(.*)$", line)
        if kk:
            d["keys"] = [x for x in kk.group(1).split() if x]
            mode = None
            continue
        h = re.match(r"^#(AXIS|SLOT|TEXT)\s*(.*)$", line)
        if h:
            if h.group(1) == "AXIS":
                cur = h.group(2).strip() or f"axis{len(d['axes'])}"
                if cur not in d["axes"]:
                    d["axes"][cur] = []
                    d["axisOrder"].append(cur)
                mode = "entry"
            elif h.group(1) == "SLOT":
                cur = h.group(2).strip() or f"slot{len(d['slots'])}"
                if cur not in d["slots"]:
                    d["slots"][cur] = []
                    d["slotOrder"].append(cur)
                mode = "entry"
            else:
                mode = "frame"
            continue
        if mode == "entry":
            e = _skel_parse_entry_line(line)
            if not e["text"]:
                continue
            if cur and cur in d["axes"]:
                d["axes"][cur].append(e)
            elif cur and cur in d["slots"]:
                d["slots"][cur].append(e)
        elif mode == "frame":
            f = _skel_parse_frame_line(line)
            if f.get("body"):
                d["frames"].append(f)
    return d


# SkeletonEngine history（メモリ内、localStorage相当）
_skel_history: dict[str, dict] = {"冒頭": {"cards": [], "texts": []}, "終盤": {"cards": [], "texts": []}}


def _skel_load_history(kind: str) -> dict:
    return _skel_history.get(kind, {"cards": [], "texts": []})


def _skel_record(kind: str, card: dict, body: str):
    h = _skel_history.setdefault(kind, {"cards": [], "texts": []})
    h["cards"].append({"a": card.get("axes", {})})
    h["texts"].append(body)
    if len(h["cards"]) > 200:
        h["cards"] = h["cards"][-200:]
        if len(h["texts"]) > 200:
            h["texts"] = h["texts"][-200:]


def _skel_card_value(card: dict, key: str):
    if key in card.get("axes", {}):
        return card["axes"][key]
    if key in card.get("mutex", {}):
        return card["mutex"][key]
    return None


def _skel_conds_pass(conds: list, card: dict) -> bool:
    for c in conds:
        cur = _skel_card_value(card, c["key"])
        if c["deny"]:
            if cur is not None and cur in c["vals"]:
                return False
        else:
            if cur is None or cur not in c["vals"]:
                return False
    return True


def _skel_adjust_weights(entries: list, axis: str, hist: dict):
    for e in entries:
        e["_w"] = e["weight"]
    if not hist or not hist.get("cards") or len(hist["cards"]) < 10:
        return
    recent = hist["cards"][-100:]
    n = len(recent)
    sum_w = sum(e["weight"] for e in entries)
    if sum_w <= 0:
        return
    for e in entries:
        obs = sum(1 for c in recent if c.get("a", {}).get(axis) == e["text"]) / n
        target = e["weight"] / sum_w
        w = e["weight"]
        if obs < 0.0001:
            w *= (1 + min(1, target * 2))
        else:
            w *= (target / obs) ** 0.7
        e["_w"] = max(e["weight"] * 0.15, min(e["weight"] * 4, w))


def _skel_weighted_pick(entries: list):
    total = sum(e.get("_w", e["weight"]) for e in entries)
    if total <= 0:
        return entries[-1] if entries else None
    r = random.random() * total
    for e in entries:
        r -= e.get("_w", e["weight"])
        if r <= 0:
            return e
    return entries[-1]


def _skel_render_parts(d: dict, card: dict, parts: list, used: list, depth: int) -> str | None:
    """部品列を文章化する。語彙が引けなければ None を返し、呼び出し側で別のテンプレートを試す。"""
    depth = depth or 0
    out = ""
    for p in parts:
        if "lit" in p:
            out += p["lit"]
            continue
        name = p["slot"]
        if name.startswith("#"):
            an = name[1:]
            v = card["axes"].get(an)
            if v is None:
                if p["optional"]:
                    continue
                return None
            forms = (card.get("axisForms") or {}).get(an)
            want = p.get("kind") or "文"
            lst = None
            if forms and not forms.get("__lit"):
                lst = forms.get(want) or forms.get("句" if want == "文" else "文") or None
            if lst and depth < 4:
                sub = None
                for f in lst:
                    before = len(used)
                    r2 = _skel_render_parts(d, card, f, used, depth + 1)
                    if r2 is not None:
                        sub = r2
                        break
                    del used[before:]   # 失敗したテンプレートの語彙は巻き戻す
                if sub is None:
                    if p["optional"]:
                        continue
                    return None
                out += sub
                continue
            out += v
            continue
        # 裸タグに埋め込まれた #軸名 をカードの値へ解決する
        need = []
        for tg in p.get("need", []):
            if tg.startswith("#"):
                tv = card["axes"].get(tg[1:])
                if tv is None:
                    return None
                need.append(tv)
            else:
                need.append(tg)
        # スロット名が「・」で終わるときは、先頭の解決済みタグをスロット名に
        # 連結してから辞書を引く（被り名詞・@#被り対象 → スロット「被り名詞・道具」）。
        # 連結に使ったタグは語彙の絞り込みには使わない。
        pool_key = name
        need_for_filter = need
        if name.endswith("・") and need:
            pool_key = name + need[0]
            need_for_filter = need[1:]
        pool = d["slots"].get(pool_key, [])
        if not pool:
            if p["optional"]:
                continue
            return None
        cand = []
        for e in pool:
            if any(t in e["tags"] for t in p.get("deny", [])):
                continue
            if any(t not in e["tags"] for t in need_for_filter):
                continue
            if not _skel_conds_pass(e.get("conds", []), card):
                continue
            if any(card.get("mutex", {}).get(k) is not None and card["mutex"][k] != v
                   for k, v in e.get("mutex", {}).items()):
                continue
            dup = False
            for u in used:
                if u is e:
                    dup = True
                    break
                um = u.get("mutex", {})
                for k, v in um.items():
                    if e.get("mutex", {}).get(k) is not None and e["mutex"][k] != v:
                        dup = True
                        break
                if dup:
                    break
            if dup:
                continue
            cand.append(e)
        if not cand:
            if p["optional"]:
                continue
            return None
        pick = _skel_weighted_pick(cand)
        used.append(pick)
        out += pick["text"]
    return out


def _skel_draw_card(d: dict, hist: dict) -> dict:
    card = {"axes": {}, "mutex": {}, "axisForms": {}}
    for axis in d["axisOrder"]:
        pool = d["axes"].get(axis, [])
        cand = [e for e in pool if _skel_conds_pass(e.get("conds", []), card) and not any(card.get("mutex", {}).get(k) is not None and card["mutex"][k] != v for k, v in e.get("mutex", {}).items())]
        if not cand:
            continue
        _skel_adjust_weights(cand, axis, hist)
        pick = _skel_weighted_pick(cand)
        if pick:
            card["axes"][axis] = pick["text"]
            if pick.get("forms"):
                card["axisForms"][axis] = pick["forms"]
            for k, v in pick.get("mutex", {}).items():
                card["mutex"][k] = v
    return card


def _skel_too_similar(card: dict, hist: dict, keys: list | None = None) -> bool:
    """keys が指定されていれば、その軸だけを比べて意味的重複を判定する。"""
    recent = hist.get("cards", [])[-12:]
    ks = keys if keys else None
    for c in recent:
        a = c.get("a", {})
        if ks:
            common = sum(1 for k in ks if k in card["axes"] and k in a)
            equal = sum(1 for k in ks if k in card["axes"] and k in a and a[k] == card["axes"][k])
        else:
            common = sum(1 for k in card["axes"] if k in a)
            equal = sum(1 for k in card["axes"] if k in a and a[k] == card["axes"][k])
        if common > 0 and equal / common >= 0.6:
            return True
    return False


def _skel_realize(d: dict, card: dict, min_chars: int, max_chars: int, hist: dict, tries: int, dedup: bool) -> str:
    """カードをフレームに流し込んで本文を作る。条件に合う本文が無ければ空文字。"""
    frames = [f for f in d["frames"] if _skel_conds_pass(f.get("conds", []), card)]
    if not frames:
        return ""
    for _ in range(tries):
        frame = _skel_weighted_pick(frames)
        if not frame:
            continue
        out = _skel_render_parts(d, card, frame.get("parts", []), [], 0)
        if out is None:
            continue
        body = re.sub(r"\s+", "", out)
        if not body or len(body) < min_chars or len(body) > max_chars:
            continue
        if dedup and body in (hist.get("texts") or []):
            continue
        return body
    return ""


def skel_generate(d: dict, opts: dict) -> dict | str:
    kind = opts.get("kind", "冒頭")
    min_chars = opts.get("minChars", 18)
    max_chars = opts.get("maxChars", 140)
    tries = opts.get("tries", 120)
    card_tries = opts.get("cardTries", 60)
    hist = _skel_load_history(kind)
    keys = d.get("keys") or None
    for _ in range(card_tries):
        card = _skel_draw_card(d, hist)
        if _skel_too_similar(card, hist, keys):
            continue
        body = _skel_realize(d, card, min_chars, max_chars, hist, tries, True)
        if not body:
            continue
        _skel_record(kind, card, body)
        return {"text": (d.get("prefix", "") or "") + body + (d.get("suffix", "") or ""),
                "body": body, "axes": card.get("axes", {}), "mutex": card.get("mutex", {})}
    # 重複チェックを外したフォールバック
    card2 = _skel_draw_card(d, hist)
    body2 = _skel_realize(d, card2, min_chars, max_chars, hist, tries, False)
    if not body2:
        return ""
    _skel_record(kind, card2, body2)
    return {"text": (d.get("prefix", "") or "") + body2 + (d.get("suffix", "") or ""),
            "body": body2, "axes": card2.get("axes", {}), "mutex": card2.get("mutex", {})}


# ============================================================
# 構造タグ
#   タグの読み手は、この辞書と生成の仕組みを何も知らない執筆AIである。
#   渡すのは物語の条件だけにする。文をどの部品で組み立てたかを表す軸は
#   書き手の判断材料にならないため出さない。
# ============================================================

# 文を組み立てるための軸。値そのものは文中に現れない。
_SKEL_INTERNAL_AXES = {
    "文法クラス", "壊れ方", "被り対象", "合成問題",
    "目的の文型", "目的動詞", "目的軸",
    "異変の文型", "逸脱", "異変軸",
    "事件の文型", "進行中の用件", "経過の時点", "事件軸",
    "制度軸", "行政の話題", "行政の書式",
    "時間の文型", "局面軸", "犠牲軸", "死の主体", "死の手段",
    "死の様式", "殺す主体", "殺す手段",
    "死合成軸", "決着軸", "時間軸",
}

# 物語の内容を持つ軸と、タグに出すときの呼び名。
# 値は文中に現れた語句をそのまま出す。軸値自体は出さない。
_SKEL_NARRATIVE = [
    {"axis": "壊れ方", "label": "問題", "cut": ["発生時点", "発生場所"]},
    {"axis": "逸脱", "label": "異変", "cut": []},
    {"axis": "目的動詞", "label": "目的", "cut": []},
    {"axis": "死の手段", "label": "死に様", "cut": []},
    {"axis": "殺す手段", "label": "殺し様", "cut": []},
]


def _skel_narrative_phrase(body: str, key: str, axes: dict, cut: list) -> str:
    """body のうち、key を含む最小の連続部分を取り出す。
       遡りは読点と括弧で止め、cut に挙げた軸の値は問題そのものではないので落とす。"""
    i = body.find(key)
    if i < 0:
        return ""
    e = i + len(key)
    if body[e:e + 5] == "という事態":
        e += 5
    st = i
    while st > 0 and body[st - 1] not in "、。「」":
        st -= 1
    txt = body[st:e]
    for name in cut:
        v = axes.get(name)
        if not v:
            continue
        at = txt.find(v)
        if at >= 0:
            txt = txt[at + len(v):]
    return re.sub(r"^(そこへ|そのまま)", "", txt)


def skel_narrative_tags(result: dict) -> list:
    """執筆AIに渡す構造タグの配列を返す。"""
    tags = []
    axes = (result or {}).get("axes") or {}
    body = (result or {}).get("body") or ""
    for k, v in axes.items():
        if not v or k in _SKEL_INTERNAL_AXES:
            continue
        tags.append(f"{k}={v}")
    for n in _SKEL_NARRATIVE:
        key = axes.get(n["axis"])
        if not key:
            continue
        txt = _skel_narrative_phrase(body, key, axes, n["cut"])
        if txt:
            tags.append(f"{n['label']}={txt}")
    return tags


def strip_markdown(text: str) -> str:
    if not text:
        return text
    text = re.sub(r"```[\s\S]*?```", "", text)
    text = re.sub(r"~~~[\s\S]*?~~~", "", text)
    text = re.sub(r"`+([^`\n]*?)`+", r"\1", text)
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\[([^\]]*)\]\[[^\]]*\]", r"\1", text)
    text = re.sub(r"<https?://[^>]+>", "", text)
    text = re.sub(r"^[ \t]*#{1,6}[ \t]*", "", text, flags=re.MULTILINE)
    text = re.sub(r"^[ \t]*>+[ \t]?", "", text, flags=re.MULTILINE)
    text = re.sub(r"^[ \t]*[-*+][ \t]+", "", text, flags=re.MULTILINE)
    text = re.sub(r"^[ \t]*\d+\.[ \t]+", "", text, flags=re.MULTILINE)
    text = re.sub(r"^[ \t]*([-*_])[ \t]*\1[ \t]*\1[\1 \t]*$", "", text, flags=re.MULTILINE)
    text = re.sub(r"\*\*\*([^\*\n]+?)\*\*\*", r"\1", text)
    text = re.sub(r"___([^_\n]+?)___", r"\1", text)
    text = re.sub(r"\*\*([^\*\n]+?)\*\*", r"\1", text)
    text = re.sub(r"__([^_\n]+?)__", r"\1", text)
    text = re.sub(r"~~([^~\n]+?)~~", r"\1", text)
    text = re.sub(r"(?<!\*)\*([^\*\n]+?)\*(?!\*)", r"\1", text)
    text = re.sub(r"(?<!_)_([^_\n]+?)_(?!_)", r"\1", text)
    text = re.sub(
        r"^[ \t]*\|?[ \t]*:?-{2,}:?[ \t]*(\|[ \t]*:?-{2,}:?[ \t]*)+\|?[ \t]*$",
        "", text, flags=re.MULTILINE)
    text = text.replace("|", " ")
    text = re.sub(r"<[^<>\n]{1,200}>", "", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text


# ============================================================
# マルコフ連鎖エンジン
# ============================================================

def is_english_text(text: str, threshold: float = 0.5) -> bool:
    if not text:
        return False
    ascii_count = sum(1 for c in text if ord(c) < 128)
    return (ascii_count / len(text)) >= threshold


def build_markov_chain(text: str, order: int):
    order = max(1, int(order))
    chain: dict[str, list[str | None]] = {}
    starts: list[str] = []
    text_split = text.replace("。", "。\n")
    lines = [line.strip() for line in text_split.splitlines() if len(line.strip()) > order]
    if not lines:
        return None
    for line in lines:
        chars = list(line)
        starts.append("".join(chars[:order]))
        for i in range(len(chars) - order + 1):
            gram = "".join(chars[i:i + order])
            next_char = chars[i + order] if (i + order) < len(chars) else None
            chain.setdefault(gram, []).append(next_char)
    return {"chain": chain, "starts": starts}


def generate_sentence(chain_data: dict, order: int, min_len: int = None, max_len: int = None) -> str:
    if not chain_data:
        return ""
    order = max(1, int(order))
    chain = chain_data["chain"]
    starts = chain_data["starts"]
    if not starts:
        return ""
    min_length = min_len if min_len is not None else MARKOV_SENTENCE_MIN_CHARS
    max_length = max_len if max_len is not None else MARKOV_SENTENCE_MAX_CHARS
    for _ in range(100):
        current_gram = random.choice(starts)
        result = current_gram
        while len(result) < max_length:
            next_chars = chain.get(current_gram)
            if not next_chars:
                break
            next_char = random.choice(next_chars)
            if next_char is None:
                break
            result += next_char
            current_gram = (current_gram + next_char)[-order:]
        if len(result) >= min_length:
            return result
    return ""


# マルコフチェーンのキャッシュ
_markov_cache: dict[str, dict] = {}


def _get_chain(text: str, order: int, cache_key: str):
    key = f"{cache_key}@{order}"
    if key in _markov_cache:
        return _markov_cache[key]
    c = build_markov_chain(text, order)
    _markov_cache[key] = c
    return c


def generate_markov_one_liner(
    text: str,
    order: int,
    char_limit: int = 80,
    cache_key: str = "__one",
    randomize_precision: bool = False,
) -> str:
    if not text:
        return ""
    cleaned = strip_markdown(text)
    if not cleaned.strip():
        return ""
    is_eng = is_english_text(cleaned)
    # フロー代替行と題材断片は行ごとに抽選し、その他の1行は精度4を使う。
    base_order = random.randint(2, 4) if randomize_precision else 4
    chain = _get_chain(cleaned, base_order, cache_key)
    if not chain:
        return ""
    s = generate_sentence(chain, base_order, MARKOV_SENTENCE_MIN_CHARS, MARKOV_SENTENCE_MAX_CHARS)
    if not s:
        return ""
    s = s.replace("\r", "").replace("\n", " ").strip()
    if len(s) > char_limit:
        cut = s[:char_limit]
        for p in ["。", "、", ".", "!", "？", "?", "！"]:
            idx = cut.rfind(p)
            if idx >= 10:
                cut = cut[:idx + 1]
                break
        s = cut.strip()
    if len(s) < MARKOV_SENTENCE_MIN_CHARS:
        return ""
    return s


def generate_markov_text(text: str, order: int, line_count: int, char_limit: int, cache_key: str = "markov") -> str:
    if not text:
        return ""
    cleaned = strip_markdown(text)
    if not cleaned.strip():
        return ""
    is_eng = is_english_text(cleaned)
    base_order = max(1, int(order))
    if MARKOV_FLUCTUATION == 1:
        candidate_orders = [1, 2, 3, 4]
    else:
        candidate_orders = [base_order]
    pool = []
    for o in candidate_orders:
        chain = _get_chain(cleaned, o, cache_key)
        if chain:
            pool.append({"order": o, "chain": chain})
    if not pool:
        return ""
    sentences = []
    current_len = 0
    generated = 0
    fails = 0
    while generated < line_count and current_len < char_limit:
        sel = random.choice(pool)
        s = generate_sentence(sel["chain"], sel["order"], MARKOV_SENTENCE_MIN_CHARS, MARKOV_SENTENCE_MAX_CHARS)
        if not s or len(s) < MARKOV_SENTENCE_MIN_CHARS:
            fails += 1
            if fails >= 100:
                break
            continue
        sentences.append(s)
        current_len += len(s) + 1
        generated += 1
        fails = 0
        if current_len > char_limit:
            break
    return "\n".join(sentences)


def generate_flow_fallback_line(prefix: str, markov_text: str, char_limit: int, cache_key: str = "__fb") -> str:
    """スロット/骨格失敗時の代替：マルコフ.txtの1行マルコフで「冒頭は、〜」形式"""
    body = generate_markov_one_liner(
        markov_text, 4, max(10, char_limit - len(prefix)), cache_key, randomize_precision=True
    )
    if not body:
        return ""
    body = re.sub(r"^[\s、。・「」（）()]+", "", body)
    body = re.sub(r"^(?:冒頭|終盤)は、\s*", "", body)
    if not body:
        return ""
    return prefix + body


# ============================================================
# フロー指示文
# ============================================================

# 題材断片の注記。書式は本文へ写さず、語ごとに対応物へ割り当てて状態を移す。
THEME_NOTE = "↑\nこれは題材断片。語ごとに対応物を割り当て、位置、所有、形状、可否を場面ごとに移す。注記、区切り、語と値の組は書式として扱い、本文へ写さない。主題や教訓として書かない。"
DATA_NOTE = "これは題材断片。語ごとに対応物を割り当て、状態を場面ごとに移す。注記、区切り、語と値の組は書式として扱い、本文へ写さない。"


FALLBACK_THEME_LINE = "人物と物と場所を一つずつ置き、その位置と所有を次の場面で変える。"


def fallback_theme_fragment(text: str, limit: int) -> str:
    """1行マルコフが空を返したときの題材断片。語を必ず1行分プロンプトへ渡す。"""
    n = max(1, limit)
    if text:
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        if lines:
            line = random.choice(lines)
            return line[: max(1, min(n, len(line)))]
    return FALLBACK_THEME_LINE[: max(1, min(n, len(FALLBACK_THEME_LINE)))]


FLOW_NOTE = {
    "冒頭": {
        "skel": "↑\nこれが冒頭の流れ。文の直後の［ ］は、この冒頭に課された物語機能の指定である。タグの全項目を厳守して書き、どれも外さないこと。指定文とタグの値は書式として扱い、その語を本文の語彙・固有名詞として置かない。値が指す事柄を語ごとに対応物へ割り当て、本編の人物、物、行動、条件として本文中に置き、読者がその場面を読むだけで何が起きているかを追える形にする。対応物の位置、所有、形状、可否を場面ごとに移し、前の場面と同じ状態のまま話題に出る場面を作らない。特に犠牲、喪失、トラブルの指定は回避、軽減、後出しの撤回を禁止する。後に使う要素は、初出の性質と利用条件から接続する。全ての言及へ後の回収を割り当てない。本文の1行目にこの文を書かない。1行目は、人物が誰かへ働きかける発話か、その働きかけへの反応から始める。状況の要約、時刻や場所の説明、人物紹介から始めない。",
        "slot": "↑\nこれが冒頭の流れ。文の直後の［ ］は、この冒頭に課された物語機能の指定である。タグの全項目を厳守して書き、どれも外さないこと。指定文とタグの値は書式として扱い、その語を本文の語彙・固有名詞として置かない。値が指す事柄を語ごとに対応物へ割り当て、本編の人物、物、行動、条件として本文中に置き、読者がその場面を読むだけで何が起きているかを追える形にする。対応物の位置、所有、形状、可否を場面ごとに移し、前の場面と同じ状態のまま話題に出る場面を作らない。特に犠牲、喪失、トラブルの指定は回避、軽減、後出しの撤回を禁止する。後に使う要素は、初出の性質と利用条件から接続する。全ての言及へ後の回収を割り当てない。本文の1行目にこの文を書かない。1行目は、人物が誰かへ働きかける発話か、その働きかけへの反応から始める。状況の要約、時刻や場所の説明、人物紹介から始めない。",
        "markov": "↑\nこれが冒頭の流れ。接続が意味を確定しない場合も、読み取れる人物、対象、動作、条件の語ごとに対応物を割り当て、本編で成立する具体的な場面を作る。対応物の位置、所有、形状、可否を場面ごとに移す。解釈できない接続を、伏線、主題、不条理、人物の分からないという発言へ移さない。本文の1行目にこの文を書かず、人物の働きかけか反応から始める。",
    },
    "終盤": {
        "skel": "↑\nこれが終盤の流れ。文の直後の［ ］は、この結末に課された物語機能の指定である。タグの全項目を厳守して書き、どれも外さないこと。指定文とタグの値は書式として扱い、その語を本文の語彙・固有名詞として置かない。値が指す事柄を語ごとに対応物へ割り当て、本編の人物、物、行動として本文中に置く。特に犠牲に死亡が指定された場合は、その死因のまま必ず死亡エンドとして直接描け。死亡のぼかし、生存へのすり替え、直前の回避は禁止する。終盤の結果を、本文で成立した条件、人物の知識、行動から実現する。中心課題の結果を対応物の最終状態として確定し、別の物を指す構成にしない。対応物の状態は場面ごとに異ならせ、初出の性質と利用条件を保つ。語句や数値の再登場だけで決着の根拠にしない。終盤の要素は、本題が決着する直前〜最中（山場）の攻防や選択の中で使い切る。本題が決着した後の振り返り・おさらい・後日談・今後を語るまとめの場面そのものを一切書かず、決着がついた直後のその場限りの短い反応や一言で本文を終える。本文の最終行は人物の発話行とし、この文をそのまま書かない。結末の要約、主題、教訓として書かない。",
        "slot": "↑\nこれが終盤の流れ。文の直後の［ ］は、この結末に課された物語機能の指定である。タグの全項目を厳守して書き、どれも外さないこと。指定文とタグの値は書式として扱い、その語を本文の語彙・固有名詞として置かない。値が指す事柄を語ごとに対応物へ割り当て、本編の人物、物、行動として本文中に置く。特に犠牲に死亡が指定された場合は、その死因のまま必ず死亡エンドとして直接描け。死亡のぼかし、生存へのすり替え、直前の回避は禁止する。終盤の結果を、本文で成立した条件、人物の知識、行動から実現する。中心課題の結果を対応物の最終状態として確定し、別の物を指す構成にしない。対応物の状態は場面ごとに異ならせ、初出の性質と利用条件を保つ。語句や数値の再登場だけで決着の根拠にしない。終盤の要素は、本題が決着する直前〜最中（山場）の攻防や選択の中で使い切る。本題が決着した後の振り返り・おさらい・後日談・今後を語るまとめの場面そのものを一切書かず、決着がついた直後のその場限りの短い反応や一言で本文を終える。本文の最終行は人物の発話行とし、この文をそのまま書かない。結末の要約、主題、教訓として書かない。",
        "markov": "↑\nこれが終盤の流れ。文中の要素は本編と無関係な小道具を無理に生やさず、本題が決着する直前〜最中（山場）の出来事や状況の変化へ自然に溶け込ませて使い切る。本題が決着した後の振り返り・おさらい・後日談・今後を語るまとめの場面そのものを一切書かず、決着がついた直後のその場限りの短い反応や一言で本文を終える。結末の要約、主題、教訓として書かない。本文の最終行は人物の発話行とする。",
    },
}


def _normalize_flow_text(text: str) -> str:
    if not text:
        return ""
    return text.replace("\ufeff", "").replace("\r\n", "\n").replace("\r", "\n")


# スロット辞書キャッシュ
_slot_dict_cache: dict[str, dict] = {}


def _get_slot_dict(key: str, text: str) -> dict | None:
    if not text:
        return None
    hit = _slot_dict_cache.get(key)
    if hit and hit.get("src") == text:
        return hit.get("dict")
    try:
        d = slot_parse_dict(text)
    except Exception:
        return None
    if not d or not d.get("frames"):
        return None
    _slot_dict_cache[key] = {"src": text, "dict": d}
    return d


# 骨格辞書キャッシュ
_skel_dict_cache: dict[str, dict] = {}


def _get_skeleton_dict(key: str, text: str) -> dict | None:
    if not text:
        return None
    hit = _skel_dict_cache.get(key)
    if hit and hit.get("src") == text:
        return hit.get("dict")
    try:
        d = skel_parse_dict(text)
    except Exception:
        return None
    if not d or not d.get("frames"):
        return None
    _skel_dict_cache[key] = {"src": text, "dict": d}
    return d


def generate_slot_flow_line(kind: str, files: dict, char_limit: int) -> str:
    limit = max(30, int(char_limit))
    prefix = kind + "は、"
    dict_text = files.get("openingSlot") if kind == "冒頭" else files.get("endingSlot")
    if not dict_text:
        return ""
    d = _get_slot_dict(kind, _normalize_flow_text(dict_text))
    if not d:
        return ""
    body_max = limit - len(prefix) - len(d.get("suffix", ""))
    if body_max < 12:
        return ""
    recent: set[str] = set()
    line = slot_generate_flow(d, {
        "verbatimRate": 0, "corpusLines": [],
        "minChars": 12, "maxChars": body_max,
        "tries": 200, "recent": recent,
    })
    if not line:
        return ""
    line = line.replace("\r", "").replace("\n", " ").strip()
    if not line or len(line) > limit:
        return ""
    return line


def generate_skeleton_flow_line(kind: str, files: dict, char_limit: int) -> tuple[str, str]:
    """骨格カードから冒頭/終盤の1行を生成。戻り値: (行, ソース種別)"""
    limit = max(30, int(char_limit))
    dict_text = files.get("openingSlot") if kind == "冒頭" else files.get("endingSlot")
    d = _get_skeleton_dict(kind, _normalize_flow_text(dict_text or ""))
    if not d:
        return "", ""
    result = skel_generate(d, {
        "kind": kind, "minChars": 18, "maxChars": max(20, limit - 10),
        "tries": 120, "cardTries": 60,
    })
    if not result or not isinstance(result, dict) or not result.get("text"):
        return "", ""
    line = result["text"].replace("\r", "").replace("\n", " ").strip()
    if not line or len(line) > limit:
        return "", ""
    # 構造タグ行を同梱。出すのは物語の条件だけ。文の組み立てを表す軸は含めない。
    tags = skel_narrative_tags(result)
    if tags:
        return line + "\n［" + "｜".join(tags) + "］", "skel"
    return line, "skel"


# ============================================================
# 視点キャラ固定
# ============================================================

_group_fix_cache: dict[str, str] = {}


def fixed_hero_name() -> str:
    v = FIXED_HERO
    if not v or v == "0" or v == "random" or v == "ランダム":
        return ""
    if v.startswith("group:"):
        mid = v[len("group:"):]
        names = group_member_names(mid)
        if not names:
            return ""
        if mid not in _group_fix_cache:
            _group_fix_cache[mid] = random.choice(names)
        return _group_fix_cache[mid]
    return v


def hero_entry_for_name(name: str) -> str:
    """キャラ名から「AA　名前」形式のエントリを検索"""
    if not name:
        return ""
    search = name
    if search == "ペニサス伊藤":
        search = "ペニサス"
    if search == "都村トソン":
        search = "トソン"
    all_chars = BOON_CHARACTERS + MONA_CHARACTERS + TANO_CHARACTERS
    # 完全一致を優先
    for entry in all_chars:
        en = hero_entry_name(entry)
        if en == search or en == name:
            return entry
    # 部分一致フォールバック
    for entry in all_chars:
        if search in entry:
            return entry
    return ""


def hero_entry_name(entry: str) -> str:
    i = entry.rfind("　")
    return entry[i + 1:] if i >= 0 else entry


def _hero_entry_candidates(files: dict | None = None) -> list[str]:
    """視点行から拾う「AA＋全角スペース＋名前」の候補一覧（長い順）"""
    cands = set(BUGAI_CHARACTERS)
    text = (files or {}).get("charaTemplate") if files else None
    if text:
        _header, _sep, rows = _parse_template(text)
        for r in rows:
            core = (r[0] or "").split("（")[0].strip()
            aa = (r[1] or "").strip() if len(r) >= 2 else ""
            if core and aa:
                cands.add(aa + "　" + core)
    return sorted((c for c in cands if c), key=len, reverse=True)


def hero_names_from_text(hero_text: str, files: dict | None = None) -> list[str]:
    """視点行「今回の視点は[ ～ ]です」からキャラ名を取り出す。

    括弧内を候補エントリ（AA＋全角スペース＋名前）と突き合わせ、
    位置順・最長優先・重複なしで拾う。AA に読点やカンマを含むキャラ
    （(,,ﾟДﾟ) や (ﾟ、ﾟﾄｿﾝ など）でも、区切り記号と取り違えない。
    """
    m = re.search(r"今回の視点は\[\s*(.+?)\s*\]です", hero_text or "")
    if not m:
        return []
    x = m.group(1)
    hits: list[tuple[int, str]] = []
    work = x
    for entry in _hero_entry_candidates(files):
        start = 0
        while True:
            i = work.find(entry, start)
            if i < 0:
                break
            hits.append((i, entry))
            start = i + len(entry)
        if entry in work:
            work = work.replace(entry, "\x00" * len(entry))
    if hits:
        hits.sort(key=lambda t: t[0])
        names = []
        for _pos, entry in hits:
            nm = hero_entry_name(entry)
            if nm and nm not in names:
                names.append(nm)
        return names
    # 候補エントリに一つも一致しない表記のときのフォールバック
    if "：" in x:
        x = x.split("：", 1)[1]
    names = []
    for chunk in re.split(r"[、,]", x):
        parts = [p for p in chunk.split("　") if p.strip()]
        if parts:
            names.append(parts[-1].strip())
    return names


def hero_name_from_text(hero_text: str, files: dict | None = None) -> str:
    names = hero_names_from_text(hero_text, files)
    return names[0] if names else ""


# ============================================================
# キャラクター間の関係ルール（11資料対応）
# ============================================================

REL_GROUPS = {
    "nijisousaku": ("VIP", ["兄者", "弟者", "ブーン", "ドクオ", "クー", "シュー", "モララー", "ギコ", "ショボン", "シャキン"]),
    "choukasoku": ("モナーグループ", ["モナー", "ロマネスク", "しぃ", "つー", "ミセリ", "トソン"]),
    "lab": ("ラボ組", ["フォックス", "花瓶", "ヒート"]),
    "school": ("学校組", ["デレ", "キュート", "ペニサス伊藤"]),
    "matangi": ("単独（またんき）", ["またんき"]),
    "fusagiko": ("単独（フサギコ）", ["フサギコ"]),
    "iyou": ("単独（ぃょぅ）", ["ぃょぅ"]),
    "tsun": ("単独（ツン）", ["ツン"]),
    "watanabe": ("単独（渡辺さん）", ["渡辺さん"]),
    "hain": ("単独（ハイン）", ["ハイン"]),
    "di": ("単独（でぃ）", ["でぃ"]),
}

# 横断接点の表。a / b の両資料が採用された回に text を宣言する。
# when を持つ項目は、when に並ぶ資料も同時に採用されている回だけ宣言する。
# when が満たされない場合は接点なしとして扱い、通常の無関係宣言が出る。
CROSS_CONTACTS = [
    {"a": "hain", "b": "choukasoku",
     "text": "ハインは超加速資料のミセリと学校の友人であり、互いに面識がある。ハインが面識を持つのはミセリだけで、モナーグループの他の人物は引き続き無関係として扱う。"},
    {"a": "hain", "b": "lab",
     "text": "ハインの自宅の近隣にラボ（外観・規模は一般住宅）があり、ハインはその騒音・異常事態を「よくわからないが迷惑なもの」として認識している。ただしラボの3人の名前・素性・実態は知らない。"},
    {"a": "matangi", "b": "choukasoku",
     "text": "またんきはモナーグループの面々と互いに顔と素性を認識しているが、モナーグループのメンバーではない。利害（肉）が一致した時や偶然遭遇した時のみ関わる。"},
    {"a": "fusagiko", "b": "choukasoku", "when": ["matangi"],
     "text": "フサギコはモナーグループの面々と面識がない。フサギコがモナーグループと関わる場合、その接点はまたんき経由の個別関係に限る。"},
    {"a": "iyou", "b": "choukasoku", "when": ["matangi"],
     "text": "ぃょぅはモナーグループの面々と面識がない。ぃょぅがモナーグループと関わる場合、その接点はまたんき経由の個別関係に限る。"},
    {"a": "matangi", "b": "fusagiko",
     "text": "またんきとフサギコは互いに面識がある。フサギコはまたんきの確保を目的に動いており、またんきはフサギコを殴り合う相手として扱っている。関係の中身・距離感・口調は各キャラ資料の記載を優先する。"},
    {"a": "matangi", "b": "iyou",
     "text": "またんきとぃょぅは互いに面識がある。関係の中身・距離感・口調は各キャラ資料の記載を優先する。"},
    {"a": "fusagiko", "b": "iyou",
     "text": "フサギコとぃょぅは互いに面識がある。関係の中身・距離感・口調は各キャラ資料の記載を優先する。"},
]

HERO_PAIR_KNOWN = [
    ["ハイン", "ミセリ"],
    ["またんき", "モナー"], ["またんき", "ロマネスク"], ["またんき", "しぃ"],
    ["またんき", "つー"], ["またんき", "ミセリ"], ["またんき", "トソン"],
    ["またんき", "フサギコ"], ["またんき", "ぃょぅ"], ["フサギコ", "ぃょぅ"],
]


def hero_group_label(entry: str) -> str | None:
    name = hero_entry_name(entry)
    for key, (label, members) in REL_GROUPS.items():
        for m in members:
            if m == name or m.startswith(name) or name.startswith(m):
                return "単独" if "（" in label else label
    return None


def hero_pair_note(h1: str, h2: str) -> str:
    """別資料のキャラ2人が視点に並んだ時の短縮版・無関係宣言"""
    n1, n2 = hero_entry_name(h1), hero_entry_name(h2)
    k1 = mat_id_for_hero_name(n1)
    k2 = mat_id_for_hero_name(n2)
    if not k1 or not k2 or k1 == k2:
        return ""
    for pair in HERO_PAIR_KNOWN:
        if (pair[0] == n1 and pair[1] == n2) or (pair[0] == n2 and pair[1] == n1):
            return ""
    g1, g2 = hero_group_label(h1), hero_group_label(h2)
    s1 = n1 if g1 == "単独" else f"{n1}（{g1}）"
    s2 = n2 if g2 == "単独" else f"{n2}（{g2}）"
    return f"\n{s1}と{s2}は、互いに一切の面識・接点を持たない完全な無関係（他人）である。"


# ============================================================
# 資料が提示されていない人物の捏造防止
# ============================================================
# 採用されたキャラ資料の本文に名前が登場するのに、その人物のキャラ資料が
# 採用されていない場合、執筆AIは手元にない設定を創作して穴埋めする。
# 該当する名前を列挙し、設定の創作と登場を禁じる宣言を関係ルールに付ける。
# 検出は長い名前を先に当てて該当箇所を潰す方式とする
# （フサギコの本文中の「ギコ」など、部分一致の誤爆を防ぐため）。

ROSTER_NAMES = sorted({n for m in CHAR_MATERIALS for n in m["names"]}, key=len, reverse=True)
NAME_TO_MAT_ID = {n: m["id"] for m in CHAR_MATERIALS for n in m["names"]}


def absent_referenced_chars(selected_ids: list[str], hero_text: str | None,
                            files: dict | None) -> list[str]:
    """採用資料の本文に名前があるのに資料が不採用のキャラ名を列挙する"""
    if not files:
        return []
    adopted = [sid for sid in (selected_ids or []) if sid in NAME_TO_MAT_ID.values()]
    adopted_set = set(adopted)
    body = "\n".join(str(files.get(mid) or "") for mid in adopted)
    if not body.strip():
        return []
    heroes = set(hero_names_from_text(hero_text or "", files))
    work = body
    found: list[str] = []
    for name in ROSTER_NAMES:
        if name not in work:
            continue
        mid = NAME_TO_MAT_ID.get(name)
        if mid not in adopted_set and name not in heroes and name not in found:
            found.append(name)
        work = work.replace(name, "　")
    return found


def build_absent_char_rule(absent: list[str]) -> str:
    if not absent:
        return ""
    names = "、".join(absent)
    return (
        "\n資料が提示されていない人物："
        f"採用されたキャラ資料の本文には「{names}」という名前が登場するが、この人物たちのキャラ資料はこのプロンプトに含まれていない。"
        "資料が提示されていない人物について、容姿・体格・年齢・性格・口調・能力・過去・他者との関係を創作してはならない。"
        "想像で補完した設定を与えることも、創作した設定で場に出すことも禁止する。"
        "名前が話題に出る場合は、姿を見せない形（不在・噂・言及・名前を呼ばれる・伝聞や記録上の名前）に留め、台詞・行動・外見描写を与えてはならない。"
        "この指定はキャラ資料が同梱されていない人物にのみ適用する。資料が同梱されている人物は、資料の記載どおりに登場させてよい。"
    )


def generate_relation_rule(selected_ids: list[str], hero_text: str | None = None,
                           files: dict | None = None) -> str:
    selected = [sid for sid in selected_ids if sid in REL_GROUPS]

    def member_str(label, members):
        return label if "（" in label else f"{label}（{'、'.join(members)}）"

    def find_contact(x, y):
        for c in CROSS_CONTACTS:
            if not ((c["a"] == x and c["b"] == y) or (c["a"] == y and c["b"] == x)):
                continue
            when = c.get("when") or []
            if all(w in selected for w in when):
                return c
        return None

    lines = []
    for i in range(len(selected)):
        for j in range(i + 1, len(selected)):
            contact = find_contact(selected[i], selected[j])
            if contact:
                lines.append(contact["text"])
                continue
            g1 = REL_GROUPS[selected[i]]
            g2 = REL_GROUPS[selected[j]]
            lines.append(f"{member_str(*g1)}と{member_str(*g2)}は、互いに一切の面識・接点を持たない完全な無関係（他人）である。")
    if len(selected) == 1:
        only = REL_GROUPS[selected[0]]
        lines.append(f"{member_str(*only)}のキャラクターは、このプロンプトに記述されていない他のグループのキャラクターと互いに一切の面識・接点を持たない完全な無関係（他人）である。ただし詳細キャラ資料に関係・面識・接点の記載がある組合せは、その記載を優先する。")

    # 特殊視点で資料外キャラが出た場合の初対面指定
    # 判定は matId 所属チェック（採用リストに含まれているか）
    if hero_text and "：" in hero_text:
        hero_names = hero_names_from_text(hero_text, files)
        seen_names: set[str] = set()
        for name in hero_names:
            if not name or name in seen_names:
                continue
            seen_names.add(name)
            mid = mat_id_for_hero_name(name)
            if mid is None or mid not in selected:
                lines.append(
                    f"視点キャラクターである{name}は、このプロンプトに記述されている他のすべてのキャラクターと互いに一切の面識・接点を持たない完全な無関係（他人）である。"
                    f"旧知の仲・顔見知りとして扱うことを禁止し、顔を合わせる場合は互いに素性を知らない他者同士として描くこと："
                    f"互いの名前・素性・性格・能力・過去を知らない前提で、警戒・探り・よそよそしさ・呼び方の分からなさといった態度を持たせる。"
                    f"旧知同士のような馴染んだ口調、相手の内情を知っている前提の言動、根拠のない親密さや信頼を付加してはならない。"
                )

    if not selected and not lines:
        return ""

    rule = "キャラクター間の関係：\n" + "\n".join(lines)
    rule += "\nこの指定の趣旨は、互いに面識のないキャラクター同士を「顔を知っている」「旧知の仲」のような顔見知り・旧知扱いで描写することを防ぐことにある。顔合わせそのものを禁じる趣旨ではない。物語の展開やユーザーの指示に応じて、異なるグループのキャラクターが同じ場に現れ、顔を合わせることは許容する。その場合、両者は互いの名前・素性・性格・能力・過去を知らない前提で、警戒・探り・よそよそしさ・相手をどう呼ぶか迷う反応を持たせること。旧知同士のような馴染んだ口調、相手の内情を知っている前提の言動、根拠のない親密さや信頼、既知の関係性を勝手に付与してはならない。また、互いに知らない関係であることを示す際に「初対面」という語を地の文・台詞で使うことを禁止し、呼び方や視線・立ち位置・探り合いなどの具体的な態度と言動だけで距離を示すこと。"
    rule += "\n詳細キャラ資料に関係・面識・接点の記載がある組合せは、無関係（他人）として扱わず、資料の記載を優先すること。ただし記載された関係の範囲を超えて、顔見知り・旧知の関係へ勝手に拡張してはならない。"
    rule += build_absent_char_rule(absent_referenced_chars(selected, hero_text, files))
    return rule


# ============================================================
# 汎用キャラクター一覧（11資料対応）
# ============================================================

TEMPLATE_EXCLUDE_BY_FILE = {
    "nijisousaku": {"兄者", "弟者", "ブーン", "ドクオ", "クー", "シュー", "モララー", "ギコ", "ショボン", "シャキン"},
    "choukasoku": {"モナー", "ロマネスク", "しぃ", "つー", "ミセリ", "トソン"},
    "lab": {"花瓶", "ヒート", "フォックス"},
    "school": {"デレ", "キュート", "ペニサス伊藤"},
    "matangi": {"またんき"},
    "fusagiko": {"フサギコ"},
    "iyou": {"ぃょぅ"},
    "tsun": {"ツン"},
    "watanabe": {"渡辺さん"},
    "hain": {"ハイン"},
    "di": {"でぃ"},
}

TEMPLATE_EXCLUDE_AA_BY_FILE = {
    "nijisousaku": {"（　＾ω＾）", "('A`)", "川 ﾟ -ﾟ)", "lw´‐ _‐ﾉv", "（ ・∀・）", "(,,ﾟДﾟ)", "(´・ω・`)", "(｀･ω･´)", "（ ´_ゝ`）", "（´<_` ）"},
    "choukasoku": {"（ ´∀｀）", "（ ФωФ）", "(*ﾟーﾟ)", "(*ﾟ∀ﾟ)", "ﾐｾ*ﾟーﾟ)ﾘ", "(ﾟ、ﾟﾄｿﾝ"},
    "lab": {"i!iiﾘﾟ ヮﾟﾉﾙ", "ﾉﾊﾟ⊿ﾟ)", "爪'ー`)y‐"},
    "school": {"ζ(ﾟーﾟ*ζ", "o川*ﾟーﾟ)o", "('、`*川"},
    "matangi": {"(・∀ ・)"},
    "fusagiko": {"ミ,,ﾟДﾟ彡"},
    "iyou": {"(=ﾟωﾟ)ﾉ"},
    "tsun": {"ξﾟ⊿ﾟ)ξ"},
    "watanabe": {"从'ー'从"},
    "hain": {"从 ﾟ∀从"},
    "di": {"(#ﾟ;;-ﾟ)"},
}


# 詳細キャラ資料を持つキャラの、キャラテンプレ.txt の表に置かれた行名。
# 資料側の表記とテンプレ側の行名が異なるキャラだけを対応づける。
# キャラテンプレ.txt はこの対応表の行名で行を引き、AA では照合しない
# （AA を共有する派生キャラの行まで同じ扱いになるため）。
TEMPLATE_ROW_NAME_BY_MATERIAL_NAME = {
    "ペニサス": "ペニサス伊藤",
    "トソン": "都村トソン",
    "キュート": "素直キュート",
    "ロマネスク": "杉浦ロマネスク",
    "またんき": "斉藤またんき",
}

# 詳細キャラ資料を持つキャラの、キャラテンプレ.txt 側の行名集合。
DETAIL_MATERIAL_ROW_NAMES = {
    TEMPLATE_ROW_NAME_BY_MATERIAL_NAME.get(n, n)
    for m in CHAR_MATERIALS for n in m["names"]
}


def _is_detail_material_row(row) -> bool:
    """キャラテンプレ.txt の1行が、詳細キャラ資料を持つキャラの行かどうか。"""
    if not row:
        return False
    core = (row[0] or "").split("（")[0].strip()
    return bool(core and core in DETAIL_MATERIAL_ROW_NAMES)


def _parse_template(text: str):
    header = None
    sep = None
    rows = []
    for line in text.splitlines():
        s = line.strip()
        if not s or s[0] != "|":
            continue
        if "代表AA" in s:
            header = s
        elif re.fullmatch(r"\|[\s\-|]+\|", s):
            sep = s
        else:
            cells = [c.strip() for c in s.strip("|").split("|")]
            if len(cells) >= 2 and cells[0]:
                rows.append(cells)
    return header, sep, rows


_ABILITY_TERM_RE = re.compile(
    r"[\u3400-\u4DBF\u4E00-\u9FFF\uF900-\uFAFF\U00020000-\U0002FA1F\U00030000-\U000323AF\u3005\u3006\u3007\u303B]+"
    r"|[\u30A1-\u30FA\u30FC\u30FD\u30FE\u31F0-\u31FF\U0001B000-\U0001B16F\U0001AFF0-\U0001AFFF]{2,}"
)
_VARIATION_SELECTOR_RE = re.compile(r"[\uFE00-\uFE0F\U000E0100-\U000E01EF]")


def _extract_english_ability_terms(normalized: str) -> list[str]:
    """ノイズを除去し、大文字含む3字以上・小文字4字以上(高頻度自動除外)＋連続2語フレーズを抽出する。"""
    cleaned = re.sub(r"https?://\S+", " ", normalized or "")
    cleaned = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+", " ", cleaned)
    cleaned = re.sub(r"[@#][A-Za-z0-9_]+", " ", cleaned)
    cleaned = re.sub(r"[A-Za-z0-9-]+\.[A-Za-z0-9.-]+(?:/\S*)?", " ", cleaned)

    tokens = []
    for m in re.finditer(r"[A-Za-z\u00C0-\u024F0-9]+", cleaned):
        raw = m.group(0)
        if not re.search(r"[0-9]", raw):
            tokens.append((raw, m.start(), m.end()))

    lower_freq: dict[str, int] = {}
    total_lower = 0
    for w, _, _ in tokens:
        if w == w.lower():
            lower_freq[w] = lower_freq.get(w, 0) + 1
            total_lower += 1

    threshold = max(4, (total_lower * 8 + 999) // 1000)
    high_freq_lower = {k for k, v in lower_freq.items() if v >= threshold}

    def is_valid_word(w: str) -> bool:
        if re.search(r"(.)\1\1", w, re.I):
            return False
        if w != w.lower():
            return len(w) >= 3
        return len(w) >= 4 and w not in high_freq_lower

    out: list[str] = []
    seen: set[str] = set()
    prev_valid = None
    for w, start, end in tokens:
        if is_valid_word(w):
            key = w.lower()
            if key not in seen:
                seen.add(key)
                out.append(w)
            if prev_valid is not None and cleaned[prev_valid[2]:start] == " ":
                phrase = f"{prev_valid[0]} {w}"
                pkey = phrase.lower()
                if pkey not in seen:
                    seen.add(pkey)
                    out.append(phrase)
            prev_valid = (w, start, end)
        else:
            prev_valid = None
    return out


def extract_markov_ability_terms(markov_text: str) -> list[str]:
    """マルコフ素材から連続漢字列・連続カタカナ2字以上・英語候補を重複なしで返す。"""
    normalized = unicodedata.normalize("NFKC", strip_markdown(markov_text or ""))
    normalized = _VARIATION_SELECTOR_RE.sub("", normalized)
    terms = list(dict.fromkeys(_ABILITY_TERM_RE.findall(normalized)))
    seen_lower = {t.lower() for t in terms}
    for eng in _extract_english_ability_terms(normalized):
        k = eng.lower()
        if k not in seen_lower:
            seen_lower.add(k)
            terms.append(eng)
    return terms


def add_random_special_labels_to_template_rows(rows: list[list[str]], labels: list[str]) -> list[list[str]]:
    """各一覧行を独立に1/2で選び、立場ラベルを性格テンプレの先頭に付ける。"""
    if not labels:
        return [row[:] for row in rows]
    result = []
    for row in rows:
        out_row = row[:]
        if random.random() < 0.5:
            while len(out_row) < 4:
                out_row.append("")
            label = random.choice(labels)
            personality = out_row[3].strip()
            out_row[3] = f"{label}。{personality}" if personality else label
        result.append(out_row)
    return result


def add_random_abilities_to_template_rows(rows: list[list[str]], markov_text: str) -> list[list[str]]:
    """各一覧行を独立に1/2で能力者にし、語候補は使い切るまで重複させない。"""
    terms = extract_markov_ability_terms(markov_text)
    if not terms:
        return [row[:] for row in rows]
    random.shuffle(terms)
    term_index = 0
    result = []
    for row in rows:
        out_row = row[:]
        if random.random() < 0.5:
            if term_index >= len(terms):
                random.shuffle(terms)
                term_index = 0
            term = terms[term_index]
            term_index += 1
            while len(out_row) < 3:
                out_row.append("")
            role = out_row[2].strip()
            ability_label = f"能力者（能力：{term}）"
            out_row[2] = f"{role}、{ability_label}" if role else ability_label
        result.append(out_row)
    return result


def build_char_template(selected_ids: list[str], hero_text: str, shuryo_mode: int, files: dict) -> str:
    text = files.get("charaTemplate")
    if not text:
        return ""
    header, sep, rows = _parse_template(text)
    if not rows:
        return ""

    def pick_count(pool_size: int) -> int:
        lo = max(1, min(CHAR_TEMPLATE_MIN, CHAR_TEMPLATE_MAX))
        hi = max(lo, max(CHAR_TEMPLATE_MIN, CHAR_TEMPLATE_MAX))
        return min(pool_size, random.randint(lo, hi))

    def split_hero(src_rows):
        hero_names = hero_names_from_text(hero_text, files)
        hero_blob = norm_aa(hero_text)
        heroes, others = [], []
        for r in src_rows:
            core = r[0].split("（")[0].strip()
            aa = norm_aa(r[1]) if len(r) >= 2 else ""
            name_hit = core and (core in hero_names or ("ペニサス" in hero_names and core == "ペニサス伊藤"))
            if name_hit or (aa and aa in hero_blob):
                heroes.append(r)
            else:
                others.append(r)
        return heroes, others

    if shuryo_mode == 2:
        # モード2の一覧は、詳細キャラ資料を持つキャラの行を提示数に関わらず
        # 常に含める。ブーン系SSはキャラクターの集合が作品をまたいで共有されるため、
        # 詳細資料を読ませないモードでも、その集合のキャラをメインとして扱う。
        # 固定枠の並びは毎回シャッフルする。テンプレの行順のまま並べると、
        # 特定の行が毎回一覧の先頭に立ち、そのキャラを主人公にした話へ寄る。
        # 視点キャラの行だけは一覧の先頭へ置く。
        fixed_rows = [r for r in rows if _is_detail_material_row(r)]
        rest_rows = [r for r in rows if not _is_detail_material_row(r)]
        random.shuffle(fixed_rows)
        fixed_hero_rows, fixed_others = split_hero(fixed_rows)
        # 視点キャラは固定枠に入らない場合も一覧から漏らさない。
        hero_rows, rest = split_hero(rest_rows)
        random.shuffle(rest)
        # 固定枠の後ろに、キャラテンプレ提示数の枠だけランダムな行を加える。
        kept = fixed_hero_rows + hero_rows + fixed_others + rest[:pick_count(len(rest))]
    else:
        exclude = set()
        exclude_aa = set()
        for sid in selected_ids:
            exclude |= TEMPLATE_EXCLUDE_BY_FILE.get(sid, set())
            exclude_aa |= TEMPLATE_EXCLUDE_AA_BY_FILE.get(sid, set())
        filtered = [r for r in rows
                    if r[0].split("（")[0].strip() not in exclude
                    and (r[1].strip() if len(r) >= 2 else "") not in exclude_aa]
        hero_rows, rest = split_hero(filtered)
        random.shuffle(rest)
        slots = pick_count(len(hero_rows) + len(rest)) - len(hero_rows)
        thinned = rest[:max(0, slots)]
        kept = hero_rows + thinned
        if not kept and filtered:
            kept = [random.choice(filtered)]

    if not kept:
        return ""
    out = [
        "汎用キャラクター一覧（サブ・モブ用テンプレ）：",
    ]
    if header:
        out.append(header)
    if sep:
        out.append(sep)
    output_rows = add_random_abilities_to_template_rows(kept, files.get("markov", ""))
    # 能力者抽選とは独立して、各行の性格テンプレに立場ラベルを1/2で付与する。
    output_rows = add_random_special_labels_to_template_rows(
        output_rows, special_hero_labels_for_files(files)
    )
    for r in output_rows:
        out.append("| " + " | ".join(r) + " |")
    return "\n".join(out)


# ============================================================
# 1つのキャラ資料txt内の人物ブロックをシャッフル
# ============================================================

_WORLD_HEAD_RE = re.compile(
    r"^#{1,3}\s*(世界設定|グループ概要|組織概要|【AI用設計資料】|地理|日本政府|勢力)")


def _aa_match_key(s: str) -> str:
    return norm_aa(s).replace("｀", "'").replace("`", "'").replace("´", "'")


def _line_is_char_start(line: str, aas: list[str], names: list[str]) -> bool:
    t = (line or "").strip()
    if not t or not aas:
        return False
    if re.search(r"[「『]", t):
        return False
    nk = _aa_match_key(t)
    name_hit = any(n and n in t for n in names) if names else False
    for aa in aas:
        ak = _aa_match_key(aa)
        if not ak:
            continue
        if nk == ak:
            return True
        if nk.startswith(ak) and name_hit:
            return True
    return False


def shuffle_char_blocks_in_material(raw: str, mat_id: str) -> str:
    if not raw or not raw.strip():
        return raw or ""
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    aas = list(TEMPLATE_EXCLUDE_AA_BY_FILE.get(mat_id, []))
    names = list(TEMPLATE_EXCLUDE_BY_FILE.get(mat_id, []))
    if not aas:
        return raw
    lines = text.split("\n")
    starts = [i for i, line in enumerate(lines) if _line_is_char_start(line, aas, names)]
    if len(starts) <= 1:
        return raw
    prefix = "\n".join(lines[:starts[0]]).rstrip("\n")
    char_parts = []
    trailers = []
    for s_idx in range(len(starts)):
        from_idx = starts[s_idx]
        to_idx = starts[s_idx + 1] if s_idx + 1 < len(starts) else len(lines)
        block_lines = lines[from_idx:to_idx]
        cut = -1
        for k, bl in enumerate(block_lines):
            if _WORLD_HEAD_RE.match(bl.strip()):
                cut = k
                break
        if cut > 0:
            char_parts.append("\n".join(block_lines[:cut]).rstrip("\n"))
            trailers.append("\n".join(block_lines[cut:]).strip("\n"))
        elif cut == 0:
            trailers.append("\n".join(block_lines).strip("\n"))
        else:
            char_parts.append("\n".join(block_lines).rstrip("\n"))
    if len(char_parts) <= 1:
        return raw
    random.shuffle(char_parts)
    out = "\n\n".join(b for b in char_parts if b and b.strip())
    if prefix and prefix.strip():
        out = prefix + "\n\n" + out
    if trailers:
        tr = "\n\n".join(b for b in trailers if b and b.strip())
        if tr:
            out = out.rstrip("\n") + "\n\n" + tr
    return out


# ============================================================
# キャラ単位の優先度プール
# ============================================================

def char_priority_pool() -> list[dict]:
    pool = []
    for m in CHAR_MATERIALS:
        for name in m["names"]:
            pool.append({"char": name, "matId": m["id"]})
    return pool


def clone_char_priority() -> list[dict]:
    pool = char_priority_pool()
    random.shuffle(pool)
    return pool


def _candidates_for_char_files(file_ids: list[str]) -> list[str]:
    out = []
    seen = set()
    for fid in file_ids:
        m = char_material_by_id(fid)
        if not m:
            continue
        if fid == "nijisousaku":
            pool = BOON_CHARACTERS
        elif fid == "choukasoku":
            pool = [e for e in MONA_CHARACTERS if "またんき" not in e]
        elif fid == "matangi":
            pool = MONA_CHARACTERS
        else:
            pool = TANO_CHARACTERS
        for entry in pool:
            if any(m_name in entry for m_name in m["names"]):
                if entry not in seen:
                    seen.add(entry)
                    out.append(entry)
    return out


def choose_hero_for_char_files(file_ids: list[str], current_hero_mode: int,
                               suppress_hero: bool, files: dict) -> tuple[str, int]:
    _group_fix_cache.clear()
    fixed = fixed_hero_name()
    if fixed:
        fixed_entry = hero_entry_for_name(fixed)
        if fixed_entry:
            return f"今回の視点は[ {fixed_entry} ]です", 1

    candidates = _candidates_for_char_files(file_ids)
    if not candidates:
        candidates = BOON_CHARACTERS + MONA_CHARACTERS + TANO_CHARACTERS
    hero_text = ""
    if candidates:
        hero1 = random.choice(candidates)
        if random.random() * 100 < DOUBLE_HERO_RATE and len(candidates) >= 2:
            rest = [c for c in candidates if c != hero1]
            hero2 = random.choice(rest)
            hero_text = f"今回の視点は[ {hero1}、{hero2} ]です" + hero_pair_note(hero1, hero2)
        else:
            hero_text = f"今回の視点は[ {hero1} ]です"
    mode = current_hero_mode
    if not suppress_hero and random.random() * 100 < SPECIAL_HERO_RATE:
        sp_cands = _special_hero_candidates(files, file_ids)
        if sp_cands:
            hero_text = f"今回の視点は[ {random.choice(load_special_hero_labels())}：{random.choice(sp_cands)} ]です"
            mode = 1
    if not hero_text:
        mode = 0
    return hero_text, mode


def _special_hero_candidates(files: dict, file_ids: list[str]) -> list[str]:
    """特殊視点候補をキャラテンプレ.txtから構築"""
    text = files.get("charaTemplate")
    rows = []
    if text:
        for line in text.splitlines():
            s = line.strip()
            if not s or s[0] != "|":
                continue
            if "代表AA" in s:
                continue
            if re.fullmatch(r"\|[\s\-|]+\|", s):
                continue
            # \| をAAの一部として処理
            cells = []
            cur = ""
            i = 0
            while i < len(s):
                ch = s[i]
                if ch == "\\" and i + 1 < len(s) and s[i + 1] == "|":
                    cur += "\\|"
                    i += 2
                    continue
                if ch == "|":
                    cells.append(cur)
                    cur = ""
                    i += 1
                    continue
                cur += ch
                i += 1
            cells.append(cur)
            if cells and cells[0].strip() == "":
                cells = cells[1:]
            if cells and cells[-1].strip() == "":
                cells = cells[:-1]
            cells = [c.strip() for c in cells]
            if len(cells) >= 2 and cells[0]:
                rows.append(cells)

    adopted = set(file_ids)
    mat_by_raw_aa = {}
    all29 = BOON_CHARACTERS + MONA_CHARACTERS + TANO_CHARACTERS
    for entry in all29:
        sep = entry.rfind("　")
        nm = entry[sep + 1:] if sep >= 0 else entry
        mid = mat_id_for_hero_name(nm)
        if not mid or mid not in adopted:
            continue
        aa = entry[:sep] if sep >= 0 else entry
        mat_by_raw_aa[aa] = nm

    out = []
    seen = set()
    for r in rows:
        core = (r[0] or "").split("（")[0].strip()
        aa = (r[1] or "").strip()
        if not core or not aa:
            continue
        over = mat_by_raw_aa.get(aa)
        if over and (core == over or over in core or core in over):
            core = over
        entry = aa + "　" + core
        if entry not in seen:
            seen.add(entry)
            out.append(entry)
    if not out:
        return list(BUGAI_CHARACTERS)
    return out


# 一人称視点指定行
FIRST_PERSON_LINE = "一人称視点の形式で書くこと"


# ============================================================
# build_contents（プロンプト本体の組み立て）— 11資料対応版
# ============================================================

def first_markov_source(files: dict) -> str:
    """1本目のマルコフ素材：SS.txt、全キャラ資料、共通.txt を改行で連結する。

    素材は採用キャラ資料の選出結果に依存させない（全資料を対象にする）。
    2本目のマルコフ素材は マルコフ.txt 単体。
    """
    parts = [files.get("ss", "")]
    for m in CHAR_MATERIALS:
        if files.get(m["id"]):
            parts.append(files[m["id"]])
    if files.get("kyoutsu"):
        parts.append(files["kyoutsu"])
    return "\n".join(p for p in parts if p)


def trim_text_to_limit(text: str, limit: int) -> str:
    if not text or limit <= 0:
        return ""
    if len(text) <= limit:
        return text
    lines = text.split("\n")
    while lines and len("\n".join(lines)) > limit:
        lines.pop()
    return "\n".join(lines)


def build_merged_markov_source(sys_text: str, markov_text: str) -> str:
    a = sys_text or ""
    b = markov_text or ""
    if not a:
        return b
    if not b:
        return a
    if len(a) < len(b):
        diff_a = len(b) - len(a)
        pad_a = generate_markov_text(a, 4, 1000000, diff_a, "__pad_sys")
        if pad_a:
            a = a + "\n" + trim_text_to_limit(pad_a, diff_a)
    elif len(b) < len(a):
        diff_b = len(a) - len(b)
        pad_b = generate_markov_text(b, 4, 1000000, diff_b, "__pad_mkv")
        if pad_b:
            b = b + "\n" + trim_text_to_limit(pad_b, diff_b)
    return a + "\n" + b


def fill_markov_blocks_to_max_char(slots: list, max_char: int, current_len: int, markov_order: int) -> int:
    if not slots:
        return current_len
    slack = max_char - current_len
    if slack <= 200:
        return current_len

    for i, slot in enumerate(slots):
        remaining_slots = len(slots) - i
        budget = slack if remaining_slots == 1 else int(slack * (0.45 + random.random() * 0.1))
        if budget <= 100:
            continue

        container, idx, source, cache_key = slot
        existing = container[idx] or ""
        sep_len = 1 if existing else 0
        char_budget = budget - sep_len
        if char_budget <= 50:
            continue

        extra = generate_markov_text(source, markov_order, 1000000, char_budget, cache_key)
        extra = trim_text_to_limit(extra, char_budget)
        if extra:
            container[idx] = (existing + "\n" + extra) if existing else extra
            added = len(extra) + sep_len
            slack -= added
            current_len += added
        if slack <= 100:
            break
    return current_len


def build_contents_priority(files: dict, shuryo_mode: int, use_markov: bool,
                            markov_lines_max: int, max_char: int,
                            char_priority: list[dict] | None = None,
                            suppress_hero: bool = False, tail_text: str = "") -> dict | None:
    """モード-1/3: キャラ単位の優先度で資料を選出"""
    _group_fix_cache.clear()
    base_blocks: list[list[str]] = []
    cur_block: list[str] | None = None
    base_len = 0

    def add_base(text: str) -> bool:
        nonlocal base_len, cur_block
        if not text:
            return True
        if cur_block is None:
            cur_block = []
        cur_block.append(text)
        base_len += len(text) + 2
        return base_len <= max_char

    def seal_base():
        nonlocal cur_block
        if cur_block:
            base_blocks.append(cur_block)
            cur_block = None

    # 資料.txt（1%でマルコフ化）
    shiryou_text = files.get("shiryou")
    if shiryou_text and random.random() < 0.01:
        m = generate_markov_text(shiryou_text, 3, 10_000_000, len(shiryou_text), "shiryou")
        if m:
            shiryou_text = m
    if shuryo_mode == 3:
        if not add_base(shiryou_text or ""):
            return None
        seal_base()
    else:
        if not add_base(shiryou_text or ""):
            return None
        seal_base()
        if not add_base(files.get("ss", "")):
            return None
        seal_base()

    if shuryo_mode != 2 and files.get("kinshi"):
        if not add_base(files["kinshi"]):
            return None
        seal_base()

    if files.get("kyoutsu"):
        if not add_base(files["kyoutsu"]):
            return None
        seal_base()

    if shuryo_mode != 3:
        if not add_base("主要AAのキャラのみを使用し、モブを用意する場合も12-2の選出順序に従う"):
            return None
        seal_base()

    # マルコフ
    markov_slots = []
    if use_markov:
        effective_min = min(MARKOV_LINES_HARD_MAX, 1 if shuryo_mode == 3 else MARKOV_LINES_MIN)
        actual_max = min(MARKOV_LINES_HARD_MAX, max(effective_min, markov_lines_max))
        if shuryo_mode == 3:
            # モード3の1本目のマルコフ素材も、キャラ資料の優先度決定より先に作る。
            # 素材は SS.txt・全キャラ資料・共通.txt を連結したもので、
            # 後段で採用するキャラ資料とは独立させる。
            combined = first_markov_source(files)
            use_merged = (MERGE_MARKOV_SOURCES_MODE == 1 and random.random() < 0.5)
            if use_merged and combined and files.get("markov"):
                merged_src = build_merged_markov_source(combined, files["markov"])
                left_m = max_char - base_len
                if left_m > 0 and merged_src:
                    gen_m = generate_markov_text(merged_src, MARKOV_ORDER,
                                                 random.randint(effective_min, actual_max), left_m, "__priority_merged")
                    if gen_m:
                        if not add_base(gen_m):
                            return None
                        markov_slots.append((cur_base_block, len(cur_base_block) - 1, merged_src, "__priority_merged"))
                        if not add_base("---\n" + DATA_NOTE):
                            return None
                        seal_base()
            else:
                if combined:
                    left = max_char - base_len
                    if left > 0:
                        gen = generate_markov_text(combined, MARKOV_ORDER,
                                                  random.randint(effective_min, actual_max), left, "__c1")
                        if gen:
                            if not add_base(gen):
                                return None
                            markov_slots.append((cur_base_block, len(cur_base_block) - 1, combined, "__c1"))
                            if not add_base("---\n" + DATA_NOTE):
                                return None
                            seal_base()
                if files.get("markov"):
                    left2 = max_char - base_len
                    if left2 > 0:
                        gen2 = generate_markov_text(files["markov"], MARKOV_ORDER,
                                                   random.randint(effective_min, actual_max), left2, "markov")
                        if gen2:
                            if not add_base(gen2):
                                return None
                            markov_slots.append((cur_base_block, len(cur_base_block) - 1, files["markov"], "markov"))
                            if not add_base("---\n" + DATA_NOTE):
                                return None
                            seal_base()
        else:
            left = max_char - base_len
            if left > 0:
                gen = generate_markov_text(files.get("markov", ""), MARKOV_ORDER,
                                          random.randint(effective_min, actual_max), left, "markov")
                if gen:
                    if not add_base(gen):
                        return None
                    markov_slots.append((cur_base_block, len(cur_base_block) - 1, files.get("markov", ""), "markov"))
                    if not add_base("↑\n" + DATA_NOTE):
                        return None
                    seal_base()

    if files.get("tsuzuki"):
        if not add_base(files["tsuzuki"]):
            return None
    seal_base()

    if files.get("last"):
        if not add_base(files["last"]):
            return None
    seal_base()

    template_block_idx = len(base_blocks)

    # 冒頭フロー
    if USE_OPENING_MARKOV_MODE == 1:
        rem = max_char - base_len
        if rem > 0:
            op = ""
            op_src = ""
            if random.random() * 100 < num_or(SKELETON_RATE, 10):
                op, op_src = generate_skeleton_flow_line("冒頭", files, min(160, rem))
            if not op and random.random() * 100 < num_or(OPENING_RATE, 100):
                op = generate_slot_flow_line("冒頭", files, min(160, rem))
                if op:
                    op_src = "slot"
            if not op:
                op = generate_flow_fallback_line("冒頭は、", files.get("markov", ""), min(160, rem), "__one_opening_fb")
                if op:
                    op_src = "markov"
            if op:
                note_key = op_src if op_src in ("skel", "slot", "markov") else "markov"
                if not add_base(op + "\n" + FLOW_NOTE["冒頭"][note_key]):
                    return None
                seal_base()

    # 終盤フロー
    if USE_ENDING_MARKOV_MODE == 1:
        rem = max_char - base_len
        if rem > 0:
            en = ""
            en_src = ""
            if random.random() * 100 < num_or(SKELETON_RATE, 10):
                en, en_src = generate_skeleton_flow_line("終盤", files, min(160, rem))
            if not en and random.random() * 100 < num_or(ENDING_RATE, 100):
                en = generate_slot_flow_line("終盤", files, min(160, rem))
                if en:
                    en_src = "slot"
            if not en:
                en = generate_flow_fallback_line("終盤は、", files.get("markov", ""), min(160, rem), "__one_ending_fb")
                if en:
                    en_src = "markov"
            if en:
                note_key = en_src if en_src in ("skel", "slot", "markov") else "markov"
                if not add_base(en + "\n" + FLOW_NOTE["終盤"][note_key]):
                    return None
                seal_base()

    # テーマ提示（題材断片1行と注記）
    if USE_LAST_MARKOV_LINE_MODE == 1:
        left = max_char - base_len
        frag_limit = max(1, min(120, left - len(THEME_NOTE) - 1))
        one = generate_markov_one_liner(
            files.get("markov", ""), MARKOV_ORDER, frag_limit, randomize_precision=True
        )
        if not one:
            one = fallback_theme_fragment(files.get("markov", ""), frag_limit)
        theme_block = one + "\n" + THEME_NOTE
        # 残りが枯渇しても必ず挿入する。上限を断片分だけ繰り上げ、後続の固定ブロックも守る。
        if left < len(theme_block) + 2:
            max_char = base_len + len(theme_block) + 2
        if not add_base(theme_block):
            return None
        seal_base()

    # トーン
    tone_raw = files.get("tone")
    all_tone = [l.strip() for l in (tone_raw or "").splitlines() if l.strip()]
    if not all_tone:
        all_tone = ["コメディ", "ダーク", "ハード", "ホラー", "ミステリー"]
    random.shuffle(all_tone)
    tone_count = random.randint(0, min(MAX_TONE_COUNT, len(all_tone)))
    selected = all_tone[:tone_count]
    if tone_count == 1:
        values = [100]
    elif tone_count > 1:
        while True:
            temp = [random.randint(-100, 100) for _ in range(tone_count - 1)]
            last_val = 100 - sum(temp)
            if -100 <= last_val <= 200:
                values = temp + [last_val]
                random.shuffle(values)
                break
    else:
        values = []
    tone_lines = "\n".join(f"・{n} {v}%" for n, v in zip(selected, values))
    if not add_base("話のトーン（本編内でこの語彙を使用することを控えろ）\n" + tone_lines):
        return None
    seal_base()

    if tail_text:
        if not add_base(tail_text):
            return None
        seal_base()

    char_min = random.randint(CHAR_COUNT_MIN, CHAR_COUNT_MAX)
    char_max = enforce_char_count_width(char_min, random.randint(char_min, CHAR_COUNT_MAX))
    char_count_text = f"文字数は{char_min}~{char_max}文字"

    # キャラ資料の優先度適用
    priority = (char_priority or clone_char_priority()).copy()
    fixed_name = fixed_hero_name()
    fixed_mat_id = mat_id_for_hero_name(fixed_name) if fixed_name else None
    selected_ids: list[str] = []
    char_blocks: list[str] = []
    projected = base_len
    tried: set[str] = set()
    for p in priority:
        mid = p["matId"]
        if mid in tried:
            continue
        tried.add(mid)
        raw = files.get(mid, "")
        raw = shuffle_char_blocks_in_material(raw, mid)
        if not raw or not raw.strip():
            continue
        if projected + len(raw) + 2 + len(char_count_text) + 2 > max_char:
            break
        char_blocks.append(raw)
        selected_ids.append(mid)
        projected += len(raw) + 2

    # 固定視点の所属txtが不採用なら失敗
    if fixed_mat_id:
        raw_check = files.get(fixed_mat_id)
        if raw_check and raw_check.strip() and fixed_mat_id not in selected_ids:
            return None

    hero_text, hero_mode = choose_hero_for_char_files(selected_ids, HERO_MODE, suppress_hero, files)
    relation = generate_relation_rule(selected_ids, hero_text, files) if shuryo_mode != 2 else ""
    template = build_char_template(selected_ids, hero_text, shuryo_mode, files)

    # 視点・文字数の最終ブロック
    fp_hit = random.random() * 100 < num_or(FIRST_PERSON_RATE, 0)

    def make_final_tail():
        blocks = []
        if fixed_name and hero_text:
            blocks.append(hero_text + ("\n" + FIRST_PERSON_LINE if fp_hit else ""))
        elif not suppress_hero and hero_mode == 1 and hero_text:
            blocks.append(hero_text + ("\n" + FIRST_PERSON_LINE if fp_hit else ""))
        elif not suppress_hero and hero_mode != 0 and random.random() * 100 >= NO_HERO_RATE and hero_text:
            blocks.append(hero_text + ("\n" + FIRST_PERSON_LINE if fp_hit else ""))
        elif fp_hit and not suppress_hero and hero_text:
            blocks.append(hero_text + "\n" + FIRST_PERSON_LINE)
        blocks.append(char_count_text)
        return blocks

    final_tail = make_final_tail()

    def extra_len(blocks):
        return sum(len(x) + 2 for x in blocks if x)

    def tail_len():
        return ((len(relation) + 2) if relation else 0) + ((len(template) + 2) if template else 0)

    while selected_ids and projected + tail_len() + extra_len(final_tail) > max_char:
        if fixed_mat_id and selected_ids[-1] == fixed_mat_id:
            return None
        selected_ids.pop()
        removed = char_blocks.pop()
        projected -= len(removed) + 2 if removed else 0
        hero_text, hero_mode = choose_hero_for_char_files(selected_ids, HERO_MODE, suppress_hero, files)
        relation = generate_relation_rule(selected_ids, hero_text, files) if shuryo_mode != 2 else ""
        template = build_char_template(selected_ids, hero_text, shuryo_mode, files)
        final_tail = make_final_tail()

    final_tail = make_final_tail()
    relation = generate_relation_rule(selected_ids, hero_text, files) if shuryo_mode != 2 else ""
    template = build_char_template(selected_ids, hero_text, shuryo_mode, files)

    # 保護ブロック（関係ルール・テンプレ）
    body_blocks: list[list[str]] = []
    if char_blocks:
        body_blocks.append(list(char_blocks))
    if relation:
        body_blocks.append([relation])
        projected += len(relation) + 2
    if template:
        seal_base()
        base_blocks.insert(template_block_idx, [template])
        base_len += len(template) + 2
        projected += len(template) + 2
    seal_base()
    body_blocks.extend(base_blocks)

    if projected + extra_len(final_tail) > max_char:
        return None

    # ブロックランダム順
    if SHUFFLE_BLOCKS_MODE == 1:
        random.shuffle(body_blocks)

    pre_fill_len = sum(len(x) + 2 for b in body_blocks for x in b) + sum(len(x) + 2 for x in final_tail)
    if use_markov:
        fill_markov_blocks_to_max_char(markov_slots, max_char, pre_fill_len, MARKOV_ORDER)

    final_contents = []
    for b in body_blocks:
        final_contents.extend(b)
    final_contents.extend(final_tail)

    result_len = sum(len(x) + 2 for x in final_contents)
    if result_len > max_char:
        return None

    return {
        "contents": final_contents,
        "selectedCharFiles": selected_ids,
        "charPriority": priority,
        "heroText": hero_text,
        "heroMode": hero_mode,
        "charMaterialLength": sum(len(b) for b in char_blocks if b),
    }


def build_contents(chosen: dict, use_markov: bool, hero_mode: int, hero_text: str,
                   markov_lines_max: int, max_char: int, shuryo_mode: int = -1,
                   suppress_hero: bool = False) -> list[str] | None:
    """モード2: 従来の3グループ互換パス"""
    current_len = 0
    contents: list[str] = []

    def add(text: str) -> bool:
        nonlocal current_len
        if not text:
            return True
        contents.append(text)
        current_len += len(text) + 2
        return current_len <= max_char

    insert_ss = (shuryo_mode == 2 and random.random() < 0.5)
    if insert_ss:
        ss = files_global.get("ss")
        if ss:
            if not add(ss):
                return None

    shiryou = files_global.get("shiryou")
    if shiryou:
        if not add(shiryou):
            return None

    if shuryo_mode != 2:
        kinshi = files_global.get("kinshi")
        if kinshi:
            if not add(kinshi):
                return None

    if shuryo_mode != 2:
        kyoutsu = files_global.get("kyoutsu")
        if kyoutsu:
            if not add(kyoutsu):
                return None

    if shuryo_mode != 3 and (shuryo_mode != 2 or insert_ss):
        if not add("主要AAのキャラのみを使用し、モブを用意する場合も12-2の選出順序に従う"):
            return None

    if shuryo_mode != 2:
        # モード2では3グループの関係ルールは使わない
        selected_ids = []
        if chosen.get("ブーン"):
            selected_ids.append("nijisousaku")
        if chosen.get("モナー"):
            selected_ids.append("choukasoku")
        if chosen.get("他の人"):
            # 他の人は複数マテリアルに分散
            selected_ids.extend(["lab", "school", "matangi", "fusagiko", "iyou",
                                 "tsun", "watanabe", "hain", "di"])
        rel = generate_relation_rule(selected_ids, hero_text, files_global)
        if rel:
            if not add(rel):
                return None

    template = build_char_template([], hero_text, shuryo_mode, files_global)
    if template:
        if not add(template):
            return None

    markov_slots = []
    if use_markov:
        effective_min = 1 if shuryo_mode in (2, 3) else MARKOV_LINES_MIN
        actual_max = max(effective_min, markov_lines_max)

        if shuryo_mode in (2, 3):
            # 1本目のマルコフ素材：SS.txt・全キャラ資料・共通.txt の連結。
            combined = first_markov_source(files_global)
            markov = files_global.get("markov")
            use_merged2 = (MERGE_MARKOV_SOURCES_MODE == 1 and random.random() < 0.5)
            if use_merged2 and combined and markov:
                merged_src2 = build_merged_markov_source(combined, markov)
                left_m2 = max_char - current_len
                if left_m2 > 0 and merged_src2:
                    gen_m2 = generate_markov_text(merged_src2, MARKOV_ORDER,
                                                  random.randint(effective_min, actual_max), left_m2, "__merged")
                    if gen_m2:
                        if not add(gen_m2):
                            return None
                        markov_slots.append((contents, len(contents) - 1, merged_src2, "__merged"))
                        if not add("---\n" + DATA_NOTE):
                            return None
            else:
                if combined:
                    left = max_char - current_len
                    if left > 0:
                        gen = generate_markov_text(combined, MARKOV_ORDER,
                                                  random.randint(effective_min, actual_max), left, "__c1")
                        if gen:
                            if not add(gen):
                                return None
                            markov_slots.append((contents, len(contents) - 1, combined, "__c1"))
                            if not add("---\n" + DATA_NOTE):
                                return None
                if markov:
                    left = max_char - current_len
                    if left > 0:
                        gen2 = generate_markov_text(markov, MARKOV_ORDER,
                                                   random.randint(effective_min, actual_max), left, "markov")
                        if gen2:
                            if not add(gen2):
                                return None
                            markov_slots.append((contents, len(contents) - 1, markov, "markov"))
                            if not add("---\n" + DATA_NOTE):
                                return None
        else:
            left = max_char - current_len
            if left > 0:
                gen = generate_markov_text(files_global.get("markov", ""), MARKOV_ORDER,
                                          random.randint(effective_min, actual_max), left, "markov")
                if gen:
                    if not add(gen):
                        return None
                    markov_slots.append((contents, len(contents) - 1, files_global.get("markov", ""), "markov"))
                    if not add("↑\n" + DATA_NOTE):
                        return None

    tsuzuki = files_global.get("tsuzuki")
    if tsuzuki:
        if not add(tsuzuki):
            return None

    last = files_global.get("last")
    if last:
        if not add(last):
            return None

    # 冒頭フロー
    if USE_OPENING_MARKOV_MODE == 1:
        rem = max_char - current_len
        if rem > 0:
            op = ""
            op_src = ""
            if random.random() * 100 < num_or(SKELETON_RATE, 10):
                op, op_src = generate_skeleton_flow_line("冒頭", files_global, min(160, rem))
            if not op and random.random() * 100 < num_or(OPENING_RATE, 100):
                op = generate_slot_flow_line("冒頭", files_global, min(160, rem))
                if op:
                    op_src = "slot"
            if not op:
                op = generate_flow_fallback_line("冒頭は、", files_global.get("markov", ""), min(160, rem))
                if op:
                    op_src = "markov"
            if op:
                note_key = op_src if op_src in ("skel", "slot", "markov") else "markov"
                if not add(op + "\n" + FLOW_NOTE["冒頭"][note_key]):
                    return None

    # 終盤フロー
    if USE_ENDING_MARKOV_MODE == 1:
        rem = max_char - current_len
        if rem > 0:
            en = ""
            en_src = ""
            if random.random() * 100 < num_or(SKELETON_RATE, 10):
                en, en_src = generate_skeleton_flow_line("終盤", files_global, min(160, rem))
            if not en and random.random() * 100 < num_or(ENDING_RATE, 100):
                en = generate_slot_flow_line("終盤", files_global, min(160, rem))
                if en:
                    en_src = "slot"
            if not en:
                en = generate_flow_fallback_line("終盤は、", files_global.get("markov", ""), min(160, rem))
                if en:
                    en_src = "markov"
            if en:
                note_key = en_src if en_src in ("skel", "slot", "markov") else "markov"
                if not add(en + "\n" + FLOW_NOTE["終盤"][note_key]):
                    return None

    if USE_LAST_MARKOV_LINE_MODE == 1:
        left = max_char - current_len
        frag_limit = max(1, min(120, left - len(THEME_NOTE) - 1))
        one = generate_markov_one_liner(
            files_global.get("markov", ""), MARKOV_ORDER, frag_limit, randomize_precision=True
        )
        if not one:
            one = fallback_theme_fragment(files_global.get("markov", ""), frag_limit)
        theme_block = one + "\n" + THEME_NOTE
        # 残りが枯渇しても必ず挿入する。上限を断片分だけ繰り上げ、後続の固定ブロックも守る。
        if left < len(theme_block) + 2:
            max_char = current_len + len(theme_block) + 2
        if not add(theme_block):
            return None

    tone_raw = files_global.get("tone")
    all_tone = [l.strip() for l in (tone_raw or "").splitlines() if l.strip()]
    if not all_tone:
        all_tone = ["コメディ", "ダーク", "ハード", "ホラー", "ミステリー"]
    random.shuffle(all_tone)
    tone_count = random.randint(0, min(MAX_TONE_COUNT, len(all_tone)))
    selected_tones = all_tone[:tone_count]
    if tone_count == 1:
        values = [100]
    elif tone_count > 1:
        while True:
            temp = [random.randint(-100, 100) for _ in range(tone_count - 1)]
            last_val = 100 - sum(temp)
            if -100 <= last_val <= 200:
                values = temp + [last_val]
                random.shuffle(values)
                break
    else:
        values = []
    tone_lines = "\n".join(f"・{n} {v}%" for n, v in zip(selected_tones, values))
    if not add("話のトーン（本編内でこの語彙を使用することを控えろ）\n" + tone_lines):
        return None

    char_min = random.randint(CHAR_COUNT_MIN, CHAR_COUNT_MAX)
    char_max = enforce_char_count_width(char_min, random.randint(char_min, CHAR_COUNT_MAX))
    char_count_text = f"文字数は{char_min}~{char_max}文字"

    fp_hit = random.random() * 100 < num_or(FIRST_PERSON_RATE, 0)
    fixed = fixed_hero_name()
    fixed_entry = hero_entry_for_name(fixed) if fixed else ""

    if fixed_entry and hero_text:
        if not add(hero_text + ("\n" + FIRST_PERSON_LINE if fp_hit else "")):
            return None
        if not add(char_count_text):
            return None
    elif suppress_hero:
        if not add(char_count_text):
            return None
    elif hero_mode == 1:
        if not add(hero_text + ("\n" + FIRST_PERSON_LINE if fp_hit else "")):
            return None
        if not add(char_count_text):
            return None
    elif hero_mode == 0:
        if fp_hit and hero_text:
            if not add(hero_text + "\n" + FIRST_PERSON_LINE):
                return None
        if not add(char_count_text):
            return None
    else:
        if random.random() * 100 < NO_HERO_RATE:
            if fp_hit and hero_text:
                if not add(hero_text + "\n" + FIRST_PERSON_LINE):
                    return None
            if not add(char_count_text):
                return None
        else:
            if not add(hero_text + ("\n" + FIRST_PERSON_LINE if fp_hit else "")):
                return None
            if not add(char_count_text):
                return None

    if use_markov:
        fill_markov_blocks_to_max_char(markov_slots, max_char, current_len, MARKOV_ORDER)

    return contents


# ============================================================
# run_generation
# ============================================================

def run_generation(suppress_hero: bool = False, files: dict | None = None) -> tuple:
    global files_global
    if files:
        files_global = files

    shuryo_mode = SHURYO_ONLY_MODE
    if shuryo_mode == 0:
        shuryo_mode = random.choice([-1, 2, 3])

    if shuryo_mode in (-1, 3):
        use_markov = (shuryo_mode == 3) or (USE_MARKOV_MODE == 1)
        markov_max = min(MARKOV_LINES_HARD_MAX, MARKOV_LINES_MAX_SHURYO_MODE if shuryo_mode == 3 else MARKOV_LINES_MAX)
        for attempt in range(1, MAX_RETRY + 1):
            priority = clone_char_priority()
            result = build_contents_priority(
                files_global, shuryo_mode, use_markov, markov_max, MAX_CHAR,
                char_priority=priority, suppress_hero=suppress_hero)
            if result is None:
                if markov_max > MARKOV_LINES_MIN:
                    markov_max = max(MARKOV_LINES_MIN, markov_max - random.randint(1, 500))
                continue
            if MIN_CHAR_MATERIAL_CHARS > 0 and result.get("charMaterialLength", 0) < MIN_CHAR_MATERIAL_CHARS:
                continue
            total_len = sum(len(x) + 2 for x in result["contents"])
            if total_len <= MAX_CHAR:
                ids = result["selectedCharFiles"]
                labels = [char_material_label(i) for i in ids] or ["なし"]
                pattern = f"採用 {'、'.join(labels)}　／ モード{shuryo_mode}"
                if SHUFFLE_BLOCKS_MODE == 1:
                    pattern += "　／ ブロックランダム順"
                fixed = fixed_hero_name()
                if fixed and hero_entry_for_name(fixed):
                    pattern += f"　／ 視点固定:{fixed}"
                return "\n\n".join(result["contents"]), attempt, pattern, {}, shuryo_mode
        return None, -1, "", {}, shuryo_mode

    # モード2
    _group_fix_cache.clear()
    fixed = fixed_hero_name()
    fixed_entry = hero_entry_for_name(fixed) if fixed else ""
    chosen = {"ブーン": False, "モナー": False, "他の人": False}
    current_hero_mode = HERO_MODE
    candidates = BOON_CHARACTERS + MONA_CHARACTERS + TANO_CHARACTERS
    if fixed_entry:
        hero_text = f"今回の視点は[ {fixed_entry} ]です"
        current_hero_mode = 1
    else:
        hero1 = random.choice(candidates)
        if random.random() * 100 < DOUBLE_HERO_RATE and len(candidates) >= 2:
            rest = [c for c in candidates if c != hero1]
            hero2 = random.choice(rest)
            hero_text = f"今回の視点は[ {hero1}、{hero2} ]です" + hero_pair_note(hero1, hero2)
        else:
            hero_text = f"今回の視点は[ {hero1} ]です"
        if random.random() * 100 < SPECIAL_HERO_RATE:
            sp = _special_hero_candidates(files_global, [])
            if sp:
                hero_text = f"今回の視点は[ {random.choice(load_special_hero_labels())}：{random.choice(sp)} ]です"
                current_hero_mode = 1

    markov_max = MARKOV_LINES_MAX_SHURYO_MODE
    for attempt in range(1, MAX_RETRY + 1):
        contents = build_contents(chosen, True, current_hero_mode, hero_text,
                                  markov_max, MAX_CHAR, shuryo_mode=2, suppress_hero=suppress_hero)
        if contents is None:
            if markov_max > MARKOV_LINES_MIN:
                markov_max = max(MARKOV_LINES_MIN, markov_max - random.randint(1, 500))
            continue
        result = "\n\n".join(contents)
        if len(result) < MAX_CHAR:
            pattern = "採用 なし　／ モード2"
            if SHUFFLE_BLOCKS_MODE == 1:
                pattern += "　／ ブロックランダム順"
            if fixed_entry:
                pattern += f"　／ 視点固定:{fixed}"
            return result, attempt, pattern, chosen, 2
    return None, -1, "", chosen, 2


# ============================================================
# 資料の機械分割
# ============================================================

def _is_aa_line(s: str) -> bool:
    t = s.strip()
    if not (2 <= len(t) <= 40):
        return False
    ja = len(re.findall(r"[ぁ-んァ-ヶ一-龠]", t))
    if ja > 1:
        return False
    sym = len(re.findall(r"[^\w\s]", t))
    return sym >= 2


def _split_source(text: str) -> tuple[str, str]:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    for i, l in enumerate(lines):
        if _WORLD_HEAD_RE.match(l.strip()):
            return "\n".join(lines[i:]), "\n".join(lines[:i])
    return "", "\n".join(lines)


def _split_characters(chunk: str) -> list[tuple[str, str]]:
    lines = chunk.split("\n")
    marks = []
    for i, l in enumerate(lines):
        m = re.search(r"★\s*(.+?)\s*の欲", l)
        if m:
            marks.append((i, m.group(1).strip()))
    if not marks:
        return []
    seps = [i for i, l in enumerate(lines) if re.match(r"^[-=＝]{4,}$", l.strip())]
    starts = []
    prev_mark = -1
    for idx, name in marks:
        lo = prev_mark + 1
        cand = [x for x in seps if lo <= x < idx]
        if cand:
            lo = cand[-1] + 1
        s = lo
        for j in range(idx - 1, lo - 1, -1):
            if _is_aa_line(lines[j]):
                s = j
                break
        starts.append((s, name))
        prev_mark = idx
    out = []
    for k, (s, name) in enumerate(starts):
        e = starts[k + 1][0] if k + 1 < len(starts) else len(lines)
        body = "\n".join(lines[s:e]).strip("\n")
        body = re.sub(r"\n[-=＝]{4,}\s*$", "", body).strip("\n")
        if body:
            out.append((name, body))
    return out


def _dedupe_blocks(text: str) -> str:
    blocks = re.split(r"(?m)^(?=#{1,3}\s)", text)
    seen = set()
    out = []
    for b in blocks:
        key = re.sub(r"\s", "", b)
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(b.rstrip("\n"))
    return "\n\n".join(out)


GENPROMPT_OUT = os.path.join(OUTPUT_DIR, "genprompt.txt")


def write_genprompt(text: str) -> str:
    with open(GENPROMPT_OUT, "w", encoding="utf-8", newline="\n") as fp:
        fp.write(text)
    return GENPROMPT_OUT


def write_split_files(selected_ids: list[str], shuryo_mode: int) -> list[str]:
    targets = selected_ids if shuryo_mode != 2 else []
    world_parts = []
    char_entries = []
    for tid in targets:
        m = char_material_by_id(tid)
        if not m:
            continue
        raw = safe_read(m["file"])
        if raw is None:
            continue
        w, c = _split_source(raw)
        if w.strip():
            world_parts.append(w.strip("\n"))
        char_entries.extend(_split_characters(c))

    written = []
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    if not targets:
        for fn in ("00_world.md", "01_characters.md"):
            p = os.path.join(OUTPUT_DIR, fn)
            if os.path.exists(p):
                os.remove(p)
        return []

    if world_parts:
        world_body = _dedupe_blocks("\n\n".join(world_parts))
        world_md = (
            "# 世界設定分割（00：世界・共通仕様・地理・勢力・禁止事項）\n\n"
            "本ファイルは提示資料から機械的に分割したものである。内容の追加、要約、言い換えを行ってはならない。\n\n"
            + world_body.rstrip("\n") + "\n"
        )
        p = os.path.join(OUTPUT_DIR, "00_world.md")
        with open(p, "w", encoding="utf-8", newline="\n") as fp:
            fp.write(world_md)
        written.append(p)

    if char_entries:
        names = "、".join(n for n, _ in char_entries)
        parts = [
            "# 人物分割（01：登場人物）\n",
            "本ファイルは提示資料から機械的に分割したものである。内容の追加、要約、言い換えを行ってはならない。\n",
            "人物の区切りは `### 人物: 名前` の行である。本文中の見出しは資料に元からあるものであり、区切りではない。\n",
            f"収録人物 {len(char_entries)}名：{names}\n",
        ]
        for name, body in char_entries:
            parts.append(f"### 人物: {name}\n\n{body.strip()}\n")
        char_md = "\n".join(parts).rstrip("\n") + "\n"
        p = os.path.join(OUTPUT_DIR, "01_characters.md")
        with open(p, "w", encoding="utf-8", newline="\n") as fp:
            fp.write(char_md)
        written.append(p)

    made = {os.path.basename(x) for x in written}
    for fn in ("00_world.md", "01_characters.md"):
        if fn not in made:
            p = os.path.join(OUTPUT_DIR, fn)
            if os.path.exists(p):
                os.remove(p)
    return written


# ============================================================
# メイン実行
# ============================================================

# グローバルなファイル辞書（run_generation から参照）
files_global: dict[str, str | None] = {}


def _parse_cli_args():
    """コマンドライン引数でグローバル設定を上書きする。

    使い方例:
      python3 生成py_ユニバーサル版.py --mode=3 --stdout
      python3 生成py_ユニバーサル版.py --mode=-1 --hero=ブーン --first-person=100 --stdout
      python3 生成py_ユニバーサル版.py --mode=2 --shuffle-blocks=1 --stdout

    対応する引数:
      --mode=N             SHURYO_ONLY_MODE (0=ランダム, -1=通常, 2=モード2, 3=モード3)
      --hero=NAME          FIXED_HERO (キャラ名 or group:◯◯ or 空=ランダム)
      --markov-order=N     揺らぎOFF時のMARKOV_ORDER (0=ランダム1〜5, 1〜5=固定)
      --markov-max=N       MARKOV_LINES_MAX
      --char-min=N         CHAR_COUNT_MIN
      --char-max=N         CHAR_COUNT_MAX
      --first-person=N     FIRST_PERSON_RATE (0〜100)
      --shuffle-blocks=N   SHUFFLE_BLOCKS_MODE (0=OFF, 1=ON)
      --min-char-material=N MIN_CHAR_MATERIAL_CHARS (0=チェック無し)
      --opening-rate=N     OPENING_RATE (0〜100)
      --ending-rate=N      ENDING_RATE (0〜100)
      --stdout / -p        標準出力にプロンプト全文を出力
    """
    global SHURYO_ONLY_MODE, FIXED_HERO, MARKOV_ORDER, MARKOV_LINES_MAX
    global CHAR_COUNT_MIN, CHAR_COUNT_MAX, FIRST_PERSON_RATE
    global SHUFFLE_BLOCKS_MODE, OPENING_RATE, ENDING_RATE

    arg_map = {
        "--mode": ("SHURYO_ONLY_MODE", int),
        "--hero": ("FIXED_HERO", str),
        "--markov-order": ("MARKOV_ORDER", int),
        "--markov-max": ("MARKOV_LINES_MAX", int),
        "--char-min": ("CHAR_COUNT_MIN", int),
        "--char-max": ("CHAR_COUNT_MAX", int),
        "--first-person": ("FIRST_PERSON_RATE", int),
        "--shuffle-blocks": ("SHUFFLE_BLOCKS_MODE", int),
        "--min-char-material": ("MIN_CHAR_MATERIAL_CHARS", int),
        "--opening-rate": ("OPENING_RATE", int),
        "--ending-rate": ("ENDING_RATE", int),
    }
    for arg in sys.argv[1:]:
        if arg.startswith("--") and "=" in arg:
            key, val = arg.split("=", 1)
            if key in arg_map:
                var_name, typ = arg_map[key]
                try:
                    globals()[var_name] = typ(val)
                except (ValueError, TypeError):
                    print(f"⚠ 無視: {arg}（{typ.__name__}変換失敗）", file=sys.stderr)


if __name__ == "__main__":
    _parse_cli_args()

    # マルコフ次数のランダム化
    if MARKOV_ORDER == 0:
        MARKOV_ORDER = random.randint(1, 5)

    # ファイル読み込み
    files_global = {
        "shiryou": safe_read(always_files[0]),
        "ss": safe_read(always_files[1]),
        "nijisousaku": safe_read(nijisousaku_file),
        "choukasoku": safe_read(choukasoku_file),
        "lab": safe_read(lab_file),
        "school": safe_read(school_file),
        "matangi": safe_read(matangi_file),
        "fusagiko": safe_read(fusagiko_file),
        "iyou": safe_read(iyou_file),
        "tsun": safe_read(tsun_file),
        "watanabe": safe_read(watanabe_file),
        "hain": safe_read(hain_file),
        "di": safe_read(di_file),
        "kyoutsu": safe_read(kyoutsu_file),
        "charaTemplate": safe_read(chara_template_file),
        "kinshi": safe_read(kinshi_file),
        "last": safe_read(last_file),
        "tsuzuki": safe_read(tsuzuki_file),
        "markov": safe_read(markov_file),
        "tachiba": safe_read(tachiba_file),
        "tone": safe_read(tone_file),
        "openingSlot": safe_read(opening_slot_file),
        "endingSlot": safe_read(ending_slot_file),
    }

    # 続き.txt の文字数チェック
    tsuzuki_text = files_global.get("tsuzuki")
    tsuzuki_len = len(tsuzuki_text) if tsuzuki_text else 0
    if tsuzuki_len <= 1000:
        tail = ""
    elif tsuzuki_len < 30000:
        tail = random.choice([
            "続きを書きなさい　謎を残しなさい",
            "続きを書きなさい　大きいピンチが来る",
            "続きを書きなさい　未回収の謎や放置してる部分を回収しなさい",
            "続きを書きなさい　未回収の謎や放置してる部分を回収しなさい",
        ])
    else:
        tail = "続きを書け　最も大きいピンチを用意しろ　未解決や放置されてる部分を全部回収しろ"

    suppress_hero = (tail == "続きを書け　最も大きいピンチを用意しろ　未解決や放置されてる部分を全部回収しろ")

    # 外側リトライ
    final_result = None
    final_pattern = None
    final_chosen = {}
    final_mode = -1

    for outer in range(1, MAX_OUTER_RETRY + 1):
        r1, a1, p1, c1, m1 = run_generation(suppress_hero=suppress_hero)
        if r1 is None:
            continue
        r2, a2, p2, c2, m2 = run_generation(suppress_hero=suppress_hero)
        if r2 is not None and len(r2) > len(r1):
            final_result, final_pattern, final_chosen, final_mode = r2, p2, c2, m2
        else:
            final_result, final_pattern, final_chosen, final_mode = r1, p1, c1, m1
        break

    if final_result is None:
        print(f"⚠ エラー: 外側 {MAX_OUTER_RETRY} 回×内側 {MAX_RETRY} 回、すべて失敗しました。", file=sys.stderr)
    else:
        if tail:
            final_result = final_result + "\n\n" + tail

        # クリップボード（Windows）
        try:
            if os.name == "nt":
                process = subprocess.Popen(["clip"], stdin=subprocess.PIPE, shell=True)
                process.communicate(final_result.encode("utf-16le"))
        except Exception:
            pass

        try:
            write_genprompt(final_result)
        except Exception:
            pass

        try:
            write_split_files([], final_mode)
        except Exception:
            pass

        if "--stdout" in sys.argv or "-p" in sys.argv:
            print(final_result)
        else:
            print("=" * 60)
            print("【AI執筆エージェントへの強制実行命令】")
            print(f"プロンプト全文を生成・保存しました（{len(final_result):,}文字 ／ {final_pattern}）。")
            print(f"保存先: {GENPROMPT_OUT}")
            print("------------------------------------------------------------")
            print("今すぐ上記ファイル（genprompt.txt）の全ルールと仕様を読み込み、")
            print("規定の形式（AA＋台詞中心）で【SS本編の本文のみ】を執筆してこのチャットに出力せよ。")
            print("=" * 60)

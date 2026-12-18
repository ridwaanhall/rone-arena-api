from enum import Enum

class LanguageEnum(str, Enum):
    '''Language codes for localized content.'''
    ENGLISH = "en"
    INDONESIAN = "id"
    RUSSIAN = "ru"
    SPANISH = "es"
    PORTUGUESE = "pt"
    TURKISH = "tr"
    ARABIC = "ar"
    GERMAN = "de"
    FRENCH = "fr"
    ITALIAN = "it"
    JAPANESE = "ja"
    KOREAN = "ko"
    THAI = "th"
    VIETNAMESE = "vi"
    CHINESE_SIMPLIFIED = "zh-CN"
    CHINESE_TRADITIONAL = "zh-TW"
    KHMER = "km"
    
class LeagueLanguageEnum(str, Enum):
    '''Languages the Indonesian league site is published in.'''
    ENGLISH = "en"
    INDONESIAN = "id"


class LeagueEnum(str, Enum):
    '''Professional leagues whose live schedule the standings simulator can start from.'''
    INDONESIA = "id"
    PHILIPPINES = "ph"
    MALAYSIA = "my"
    CAMBODIA = "kh"


class RankEnum(str, Enum):
    '''Rank filter for hero statistics.'''
    ALL = "all"
    EPIC = "epic"
    LEGEND = "legend"
    MYTHIC = "mythic"
    HONOR = "honor"
    GLORY = "glory"

class SortOrderEnum(str, Enum):
    '''Sort order for query results.'''
    ASCENDING = "asc"
    DESCENDING = "desc"
    
class HeroRoleEnum(str, Enum):
    '''Enum for hero roles.'''
    TANK = "tank"
    FIGHTER = "fighter"
    ASSASSIN = "assassin"
    MAGE = "mage"
    MARKSMAN = "marksman"
    SUPPORT = "support"
    
class HeroLaneEnum(str, Enum):
    '''Enum for hero lanes.'''
    EXP = "exp"
    MID = "mid"
    ROAM = "roam"
    JUNGLE = "jungle"
    GOLD = "gold"


class VisibilityEnum(str, Enum):
    '''Visibility mode for user privacy setting update.'''
    VISIBLE = "visible"
    INVISIBLE = "invisible"


class WallpaperDeviceEnum(str, Enum):
    '''Target device for hero wallpapers.'''
    DESKTOP = "desktop"
    MOBILE = "mobile"


class NewsChannelEnum(str, Enum):
    '''Channels of the game's official news page.'''
    FOR_YOU = "for-you"
    PATCH = "patch"
    EVENTS = "events"
    ESPORTS = "esports"
    BULLETIN = "bulletin"


class VideoChannelEnum(str, Enum):
    '''Channels of the official site's video page.'''
    FOR_YOU = "for-you"
    HOT = "hot"
    HEROES = "heroes"
    PATCH = "patch"
    SKINS = "skins"


class FanArtChannelEnum(str, Enum):
    '''Channels of the official site's fan art page.'''
    NEW = "new"
    ILLUSTRATION = "illustration"
    DESIGN = "design"
    COMICS = "comics"
    FUN_CORNER = "fun-corner"


class FanArtSortEnum(str, Enum):
    '''Order of a fan art list (its posts carry no date, so there is no oldest-first).'''
    LATEST = "latest"
    POPULAR = "popular"


class LoreLanguageEnum(str, Enum):
    '''Languages the lore site is written in (it shows anything else in English).'''
    ENGLISH = "en"
    INDONESIAN = "id"
    MALAY = "ms"
    PORTUGUESE = "pt"
    SPANISH = "es"


class LoreFeedEnum(str, Enum):
    '''The lore home page's lists.'''
    NEWEST = "newest"
    HOTTEST = "hottest"


class LoreCollectionTabEnum(str, Enum):
    '''Tabs of the lore collections page.'''
    ALL = "all"
    TEASER = "teaser"
    SIDE_STORY = "side-story"
    COMIC = "comic"


class LoreSortEnum(str, Enum):
    '''Order of the lore collections.'''
    NEWEST = "newest"
    OLDEST = "oldest"
    HOTTEST = "hottest"


class LoreEventEnum(str, Enum):
    '''Themed event pages of the lore site.'''
    FORSAKEN_LIGHT = "forsaken-light"
    NECROKEEP = "necrokeep"


class NewsSortEnum(str, Enum):
    '''Order of a news list.'''
    LATEST = "latest"
    POPULAR = "popular"
    OLDEST = "oldest"


class SearchTypeEnum(str, Enum):
    '''What `/api/search` looks through.'''
    HEROES = "heroes"
    ITEMS = "items"
    SPELLS = "spells"
    EMBLEMS = "emblems"
    NEWS = "news"
    VIDEOS = "videos"


class FeedEnum(str, Enum):
    '''Feeds under `/api/feeds`.'''
    NEWS = "news"
    VIDEOS = "videos"
    FAN_ART = "fan-art"
    LORE = "lore"
    PATCHES = "patches"

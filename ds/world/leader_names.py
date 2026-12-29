"""The names of posse leaders (posse.py). WIKI: the lists and patterns of project-status/13-wiki-reference/data/enemies.json ("leader_names"),
as plain letters; READ (DR_Component_NamedNPC): that the first man of a posse gets such a name, put together by his faction's pattern."""
from __future__ import annotations

FIRST = (
    "Ash,Charlie,Dakota,Francis,Jean,Jesse,Jody,Kit,Marion,Pat,Ridley,Robin,Rowan,Sammy,Shea,Sky,Winter,Akira,Albert,Alexander,Alvin,An"
    "dre,Andrew,Anthony,Antonio,Archie,Arthur,Arturo,Augustin,Bart,Ben,Benjamin,Bernard,Bernardo,Bert,Bob,Calvin,Carl,Cecil,Cesar,Charl"
    "es,Chester,Clarence,Claude,Clifford,Clyde,Dan,Daniel,Dave,David,Donald,Earl,Ed,Eddie,Edgar,Edward,Edwin,Elmer,Emmanuel,Emmett,Enri"
    "que,Ernest,Ernst,Eugene,Ferdinand,Fernando,Floyd,Francisco,Frank,Fred,Friedrich,Fritz,George,Gilbert,Glenn,Grover,Guillermo,Gustav"
    "o,Guy,Hans,Harold,Harry,Haruto,Harvey,Hector,Heinrich,Helmut,Henri,Henry,Herbert,Herman,Hermann,Hiroshi,Homer,Horace,Howard,Hubert"
    ",Hugh,Ichiro,Ignacio,Isaac,Jack,Jacob,James,Jim,Jiro,Joaquin,Joe,Johann,John,Johnnie,Jose,Joseph,Juan,Julius,Karl,Kazuo,Kenneth,Ke"
    "nshin,Kiyoshi,Klaus,Koji,Kurt,Lawrence,Leo,Leon,Leonard,Leonardo,Leroy,Lester,Lewis,Lloyd,Louis,Ludwig,Luis,Luther,Martin,Marvin,M"
    "asao,Matthew,Maurice,Max,Melvin,Michael,Miguel,Milton,Morris,Nathan,Nicholas,Noboru,Norman,Oliver,Oscar,Otis,Otto,Patrick,Paul,Per"
    "cy,Peter,Philip,Philippe,Pierre,Ralph,Raymond,Raymundo,Richard,Robert,Roy,Rudolf,Rufus,Russell,Ryo,Saburo,Salvador,Samuel,Santiago"
    ",Satoshi,Shigeru,Shin,Stanley,Stephen,Takeshi,Theodore,Thomas,Tom,Toshio,Vernon,Victor,Vincente,Virgil,Wallace,Walter,Warren,Wesle"
    "y,Wilbur,Wilhelm,Will,Willard,William,Willie,Willis,Yukio,Yutaka").split(",")
LAST = (
    "Aguilar,Aguirre,Allen,Anderson,Angelica,Ashdown,Ayla,Bagley,Baker,Barrera,Becker,Beechworth,Beltran,Bennett,Bernal,Bethelbert,Bian"
    "chi,Bicker,Blair,Blakewell,Bravo,Brown,Byrne,Canning,Cano,Cardenas,Carrillo,Carter,Caruso,Castaneda,Castro,Chambers,Chen,Clark,Cla"
    "rke,Colombo,Conti,Cook,Cooper,Costa,D'Angelo,Davies,Davis,de Boer,de Leon,de Luca,de Vries,Doherty,Doyle,Dubois,Edwards,Elmstone,E"
    "sposito,Evans,Ferrara,Fischer,Fontana,Fraser,Gagnon,Gallagher,Gallo,Garcia,Giordano,Godwin,Green,Griffith,Griffiths,Hall,Harris,Ha"
    "rrison,Hayashi,Hayward,Hendriks,Hernandez,Hill,Hogwood,Huang,Hughes,Inoue,Ito,Jackson,James,Jansen,Johnson,Jones,Kelly,Kennedy,Kim"
    "ura,King,Kobayashi,Koning,Kramer,Laurent,Lee,Lewis,Li,Lin,Liu,Lombardi,Longo,Lopez,Lynch,MacDonald,MacKenzie,Makino,Mancini,Marino"
    ",Marquez,Martin,Martini,Meyer,Mitchell,Miura,Moreau,Moretti,Morgan,Morris,Mulder,Muller,Murphy,Murray,Nakamura,Navarro,Norris,Oba,"
    "O'Brien,O'Connor,O'Neill,O'Reilly,O'Sullivan,Parker,Peters,Philbert,Phillips,Prescott,Price,Quinn,Ramos,Reid,Ricci,Rios,Rizzo,Robe"
    "rts,Robinson,Robles,Romano,Ross,Rossi,Russo,Ryan,Sala,Sandoval,Sasaki,Sato,Schmidt,Schneider,Schulz,Shaw,Shimizu,Smith,Sun,Suzuki,"
    "Takahashi,Tanaka,Taylor,Thompson,Tremblay,Turner,van der Meer,Villa,Wagner,Wakefield,Walker,Walsh,Wang,Ward,Watanabe,Watson,Weber,"
    "Whipple,White,Whittock,Williams,Wilson,Wood,Wu,Xu,Yamada,Yamamoto,Yang,Young,Zhang,Zhao,Zhou").split(",")
NICK = (
    "Ace,Angel,Arrow,Badger,Beto,Billy,Blaze,Blood,Blue,Bones,Bourbon,Bronco,Bubba,Buck,Bugsy,Cal,Chepe,Chief,Chilly,Choo Choo,Cinnamon"
    ",Colorado,Cookie,Coyote,Curly,Dane,Dee,Dee Dee,Deepwater,Diablo,Diamond,Doc,Dusty,Dutch,Eagle-Eye,Fingers,Foxie,Frenchie,Gale,Gamb"
    "ler,Ghost,Gold,Goldie,Goldtooth,Gringo,Grit,Gritty,Grizzly,Grumpy,Gunner,Hammer,Happy,Hawk-Eye,Haystack,Highland,Hightower,Hitch,H"
    "ollow,Hook,Hoppy,Hops,Indigo,Inferno,Irish,Ironclad,Irongut,Ironside,Ivy,Jackrabbit,Jade,Jester,Joey,Joker,Jubilee,Judge,Keystone,"
    "Killer,Klamath,Kodiak,Lalo,Leather,Lefty,Legend,Lightfoot,Lobo,Lone Star,Longshot,Lucho,Lucky,Lynx,Maestro,Magic,Maverick,Meadow,M"
    "esa,Micky,Mo,Modoc,Mojave,Mole,Moon,Moonshine,Moose,Mountain,Mouse,Mousie,Mustang,Nacho,Nevada,Nickel,Nightshade,Noble,Nomad,Oak,O"
    "asis,Omega,One Eye,Onyx,Opal,Orion,Outback,Outlaw,Packrat,Pancho,Pepper,Pinky,Pinto,Poppy,Prarie,Pumpkin,Purple,Quick,Quickdraw,Ra"
    "iny,Ranger,Ray Ray,Rebel,Red,Redwood,Ricky,Righty,River,Rusty,Sage,Salty,Santa,Scout,Shorty,Sierra,Silver,Skeeter,Skinny,Sleepy,Sl"
    "owpoke,Snake,Southpaw,Speedy,Spicy,Stone,Strawberry,Sundance,Sunrise,Swede,Sweetness,Tex,The Kid,Thorny,Timber,Tipsy,Trailblazer,V"
    "alentine,West,Whiskey,Wolf,Wrangler,Yankee").split(",")
# danger 1 Outlanders, 2 Desperados, 3 Syndicate, 4 Legion Sangre, 5 Sangre Elite
PATTERNS = {1: ("{first}", "{last}", "{first} {last}"), 2: ('"{nick}" {last}', '{first} "{nick}" {last}'), 3: ("{title} {last}",),
            4: ("{title} {last}", "{title} {first} {last}"), 5: ("{title} {last}", "{title} {first} {last}")}
TITLES = {3: ("Boss", "Mister", "Captain", "Enforcer", "Bossman"), 4: ("Capitan", "Comandante", "Coronel", "Brigadier")}
TITLES[5] = TITLES[4]


def roll(tier: int, rng) -> str:
    tier = min(max(int(tier), 1), 5)
    return rng.choice(PATTERNS[tier]).format(first=rng.choice(FIRST), last=rng.choice(LAST), nick=rng.choice(NICK),
                                             title=rng.choice(TITLES.get(tier, ("",))))

"""Colour ids and part numbers of Rebrickable, where they are not those of LDraw.

Taken from the tables colors.csv and parts.csv on https://rebrickable.com/downloads/ (December 2026). Most ids are the
same as LDraw's, but some mean another colour: 326 is Yellowish Green in LDraw and Olive Green on Rebrickable. So
colours are matched by name.
"""
import re

_COLORS = """
0 Black; 1 Blue; 2 Green; 3 Dark Turquoise; 4 Red; 5 Dark Pink; 6 Brown; 7 Light Gray; 8 Dark Gray; 9 Light Blue;
10 Bright Green; 11 Light Turquoise; 12 Salmon; 13 Pink; 14 Yellow; 15 White; 17 Light Green; 18 Light Yellow;
19 Tan; 20 Light Violet; 21 Glow In Dark Opaque; 22 Purple; 23 Dark Blue-Violet; 25 Orange; 26 Magenta; 27 Lime;
28 Dark Tan; 29 Bright Pink; 30 Medium Lavender; 31 Lavender; 32 Trans-Black IR Lens; 33 Trans-Dark Blue;
34 Trans-Green; 35 Trans-Bright Green; 36 Trans-Red; 40 Trans-Brown; 41 Trans-Light Blue; 42 Trans-Neon Green;
43 Trans-Very Lt Blue; 45 Trans-Dark Pink; 46 Trans-Yellow; 47 Trans-Clear; 52 Trans-Purple; 54 Trans-Neon Yellow;
57 Trans-Neon Orange; 60 Chrome Antique Brass; 61 Chrome Blue; 62 Chrome Green; 63 Chrome Pink; 64 Chrome Black;
68 Very Light Orange; 69 Light Purple; 70 Reddish Brown; 71 Light Bluish Gray; 72 Dark Bluish Gray; 73 Medium Blue;
74 Medium Green; 75 Speckle Black-Copper; 76 Speckle DBGray-Silver; 77 Light Pink; 78 Light Nougat; 79 Milky White;
80 Metallic Silver; 81 Metallic Green; 82 Metallic Gold; 84 Medium Nougat; 85 Dark Purple; 86 Light Brown;
89 Royal Blue; 92 Nougat; 100 Light Salmon; 110 Violet; 112 Medium Bluish Violet; 114 Glitter Trans-Dark Pink;
115 Medium Lime; 117 Glitter Trans-Clear; 118 Aqua; 120 Light Lime; 125 Light Orange; 129 Glitter Trans-Purple;
132 Speckle Black-Silver; 133 Speckle Black-Gold; 134 Copper; 135 Pearl Light Gray; 137 Pearl Sand Blue;
142 Pearl Light Gold; 143 Trans-Medium Blue; 148 Pearl Dark Gray; 150 Pearl Very Light Gray;
151 Very Light Bluish Gray; 158 Yellowish Green; 178 Flat Dark Gold; 179 Flat Silver; 182 Trans-Orange;
183 Pearl White; 191 Bright Light Orange; 212 Bright Light Blue; 216 Rust; 226 Bright Light Yellow; 230 Trans-Pink;
232 Sky Blue; 236 Trans-Light Purple; 272 Dark Blue; 288 Dark Green; 294 Glow In Dark Trans; 297 Pearl Gold;
308 Dark Brown; 313 Maersk Blue; 320 Dark Red; 321 Dark Azure; 322 Medium Azure; 323 Light Aqua; 326 Olive Green;
334 Chrome Gold; 335 Sand Red; 351 Medium Dark Pink; 366 Earth Orange; 373 Sand Purple; 378 Sand Green;
379 Sand Blue; 383 Chrome Silver; 450 Fabuland Brown; 462 Medium Orange; 484 Dark Orange; 503 Very Light Gray;
1000 Glow in Dark White; 1001 Medium Violet; 1002 Glitter Trans-Neon Green; 1003 Glitter Trans-Light Blue;
1004 Trans-Flame Yellowish Orange; 1005 Trans-Fire Yellow; 1006 Trans-Light Royal Blue; 1007 Reddish Lilac;
1008 Vintage Blue; 1009 Vintage Green; 1010 Vintage Red; 1011 Vintage Yellow; 1012 Fabuland Orange; 1050 Coral;
1051 Pastel Blue; 1052 Glitter Trans-Orange; 1053 Opal Trans-Light Blue; 1054 Opal Trans-Dark Pink;
1055 Opal Trans-Clear; 1056 Opal Trans-Brown; 1057 Trans-Light Bright Green; 1058 Trans-Light Green;
1059 Opal Trans-Purple; 1060 Opal Trans-Bright Green; 1061 Opal Trans-Dark Blue; 1062 Vibrant Yellow;
1063 Pearl Copper; 1064 Fabuland Red; 1065 Reddish Gold; 1066 Curry; 1067 Dark Nougat; 1068 Bright Reddish Orange;
1069 Pearl Red; 1070 Pearl Blue; 1071 Pearl Green; 1072 Pearl Brown; 1073 Pearl Black; 1077 Fabuland Lime;
1080 Light Tan; 1081 Rust Orange; 1083 Two-tone Copper; 1084 Two-tone Gold; 1085 Two-tone Silver; 1086 Pearl Lime;
1088 Medium Brown; 1089 Warm Tan; 1091 Warm Yellowish Orange; 1092 Metallic Copper; 1093 Light Lilac;
1094 Trans-Medium Purple; 1095 Trans-Black; 1096 Glitter Trans-Bright Green; 1097 Glitter Trans-Medium Purple;
1098 Glitter Trans-Green; 1099 Glitter Trans-Pink; 1102 Trans-Neon Red; 1103 Pearl Titanium; 1135 Metal;
1136 Reddish Orange; 1137 Sienna Brown; 1138 Umber Brown; 1139 Opal Trans-Yellow; 1140 Neon Orange; 1141 Neon Green;
1142 Dark Olive Green; 1143 Glitter Milky White; 1144 Chrome Red; 1145 Ochre Yellow; 1146 Warm Pink;
1147 Blue Violet
"""

# LDraw colours that Rebrickable calls something else: LDraw code -> Rebrickable id. Matched by RGB value or by
# the LEGO colour they stand for.
_BY_CODE = {39: 43, 44: 236, 69: 69, 76: 76, 85: 85, 87: 1103, 89: 89, 112: 112, 137: 137, 176: 1083, 178: 178, 179: 179,
            184: 1069, 185: 1070, 186: 1071, 227: 1057, 231: 1004, 293: 1006, 368: 1062, 371: 1089}

# LDraw parts whose number has a letter at the end that Rebrickable does not use, except where the number without it is
# another part there
_WITHOUT_LETTER = set("""
21709a 2436a 2436b 2447b 2473a 2474a 2515a 2515b 2528a 2538c 2538d 2547b 2563a 25893a 2594a 2594b 2599a 2641a 2641b
2641c 2654a 2654b 2680a 2682a 2790a 2791a 27c 28974a 2922b 29c 30028b 30090b 30157a 30157b 30168b 30170b 30171b
3023b 30259a 30292a 30292b 30362a 3067a 3067b 3127a 3139b 3149d 3149e 314d 3231a 3241a 32531a 32531b 32532a 32532b
3308a 3324d 3324e 3464b 3665b 36752b 36752c 3684a 3684c 3709b 3741a 3755b 3815b 3816c 3817c 3855b 3998a 3998b 4066a
4066b 4088a 4088b 4092a 4092b 4166a 4166b 4185a 4185b 4207a 4207b 4209a 4210a 4218b 4219b 4220a 4220b 4222a 4247a
4378a 4378b 44676a 44676b 4479a 4485b 4505a 46212a 4672a 4672b 4844a 4844b 59275a 60481a 60481b 6064b 6093a 6119b
6135a 6135b 61409b 6190a 6217a 6238a 6238b 63965a 64567a 64567b 65676a 6575a 6575b 6640a 6640b 6821a 71075a 71076a
716a 716b 80400a 825a 826a 90462b 93094a
""".split())


def _key(name: str) -> str:
    name = name.lower().replace("grey", "gray").replace("satin trans", "opal trans")
    return re.sub(r"[^a-z0-9]|^rubber", "", name)  # rubber is not a colour of its own there


_BY_NAME = {_key(name): int(number) for number, name in
            (item.strip().split(None, 1) for item in _COLORS.replace("\n", " ").split(";"))}


def color_id(code: int, *names: str) -> int | None:
    """Rebrickable's id for an LDraw colour code with the given names (the first that is known counts)."""
    if code in _BY_CODE:
        return _BY_CODE[code]
    return next((_BY_NAME[_key(n)] for n in names if _key(n) in _BY_NAME), None)


def part_number(ldraw: str) -> str:
    """Rebrickable's number for an LDraw part id such as '3069b'."""
    return ldraw[:-1] if ldraw.lower() in _WITHOUT_LETTER else ldraw

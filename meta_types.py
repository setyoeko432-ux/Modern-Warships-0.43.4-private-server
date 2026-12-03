import struct

path = r"base_apk_re/extracted/assets/bin/Data/Managed/Metadata/global-metadata.dat"
buf = open(path, "rb").read()

STRING_OFF = 435572
FIELDS_OFF = 4676764
FIELDS_SIZE = 452160
TYPES_OFF = 5573436
TYPES_SIZE = 790740

FIELD_SZ = 12
TYPE_SZ = 92


def get_str(idx):
    end = buf.index(b"\x00", STRING_OFF + idx)
    return buf[STRING_OFF + idx:end].decode("utf-8", "replace")


count = TYPES_SIZE // TYPE_SZ
types = []
for i in range(count):
    base = TYPES_OFF + i * TYPE_SZ
    name_idx, ns_idx = struct.unpack_from("<ii", buf, base)
    field_start = struct.unpack_from("<i", buf, base + 36)[0]
    types.append((name_idx, ns_idx, field_start))

total_fields = FIELDS_SIZE // FIELD_SZ
targets = {
    "StaticOffer", "StaticPrice", "StaticStarterOffer", "StaticStarterOfferItem",
    "StaticBase", "StaticItemShip", "StaticItemSubsystem", "StaticServices",
    "StaticRank", "StaticGameSetting", "StaticCurrencyVisibility",
}

for i, (name_idx, ns_idx, field_start) in enumerate(types):
    name = get_str(name_idx)
    if name not in targets:
        continue
    next_start = types[i + 1][2] if i + 1 < len(types) else total_fields
    n = max(0, next_start - field_start)
    fields = []
    for f in range(field_start, field_start + n):
        fn = struct.unpack_from("<i", buf, FIELDS_OFF + f * FIELD_SZ)[0]
        fields.append(get_str(fn))
    print(f"{name} (ns={get_str(ns_idx) if ns_idx >= 0 else ''}): {fields}")
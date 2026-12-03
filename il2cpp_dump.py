"""Minimal IL2CPP metadata + binary dumper (metadata v24, ELF64/ELF32).

Reads global-metadata.dat and libil2cpp.so, resolves Il2CppType references by
locating Il2CppMetadataRegistration inside the binary, and emits a dump.cs
similar in spirit to Il2CppDumper output.
"""

import struct
import sys

TYPEDEF_SZ = 92
FIELD_SZ = 12
METHOD_SZ = 32
PARAM_SZ = 12
IMAGE_SZ = 40
ASSEMBLY_SZ = 64

# Il2CppTypeEnum values that map directly to a keyword
PRIMITIVES = {
    0x01: "void", 0x02: "bool", 0x03: "char", 0x04: "sbyte", 0x05: "byte",
    0x06: "short", 0x07: "ushort", 0x08: "int", 0x09: "uint", 0x0A: "long",
    0x0B: "ulong", 0x0C: "float", 0x0D: "double", 0x0E: "string",
    0x16: "TypedReference", 0x18: "IntPtr", 0x19: "UIntPtr", 0x1C: "object",
}

TYPE_CLASS = 0x12
TYPE_VALUETYPE = 0x11
TYPE_ARRAY = 0x14
TYPE_SZARRAY = 0x1D
TYPE_PTR = 0x0F
TYPE_GENERICINST = 0x15
TYPE_VAR = 0x13
TYPE_MVAR = 0x1E
TYPE_OBJECT = 0x1C


class Metadata:
    def __init__(self, path):
        self.buf = open(path, "rb").read()
        sanity, self.version = struct.unpack_from("<Ii", self.buf, 0)
        if sanity != 0xFAB11BAF:
            raise SystemExit("bad metadata sanity")
        # pair index p maps to file offset 8 + p*8 (pairs of int32 offset,size)
        p = lambda i: struct.unpack_from("<Ii", self.buf, 8 + i * 8)
        self.string_off, self.string_size = p(2)
        self.methods_off, self.methods_size = p(5)
        self.params_off, self.params_size = p(10)
        self.fields_off, self.fields_size = p(11)
        self.typedefs_off, self.typedefs_size = p(19)
        self.images_off, self.images_size = p(20)
        self.assemblies_off, self.assemblies_size = p(21)

    def s(self, idx):
        if idx < 0:
            return ""
        start = self.string_off + idx
        end = self.buf.find(b"\x00", start)
        if end < 0:
            return ""
        return self.buf[start:end].decode("utf-8", "replace")

    def typedefs(self):
        n = self.typedefs_size // TYPEDEF_SZ
        out = []
        for i in range(n):
            b = self.typedefs_off + i * TYPEDEF_SZ
            name = struct.unpack_from("<i", self.buf, b)[0]
            ns = struct.unpack_from("<i", self.buf, b + 4)[0]
            byval = struct.unpack_from("<i", self.buf, b + 8)[0]
            parent = struct.unpack_from("<i", self.buf, b + 20)[0]
            fstart = struct.unpack_from("<i", self.buf, b + 36)[0]
            mstart = struct.unpack_from("<i", self.buf, b + 40)[0]
            (mcount, pcount, fcount) = struct.unpack_from("<HHH", self.buf, b + 68)
            flags = struct.unpack_from("<I", self.buf, b + 32)[0]
            out.append(dict(idx=i, name=self.s(name), ns=self.s(ns), byval=byval,
                            parent=parent, fstart=fstart, mstart=mstart,
                            fcount=fcount, mcount=mcount, pcount=pcount, flags=flags))
        return out

    def fields(self):
        n = self.fields_size // FIELD_SZ
        return [struct.unpack_from("<iii", self.buf, self.fields_off + i * FIELD_SZ)
                for i in range(n)]

    def methods(self):
        n = self.methods_size // METHOD_SZ
        out = []
        for i in range(n):
            b = self.methods_off + i * METHOD_SZ
            name = struct.unpack_from("<i", self.buf, b)[0]
            ret = struct.unpack_from("<i", self.buf, b + 8)[0]
            pstart = struct.unpack_from("<i", self.buf, b + 12)[0]
            pcount = struct.unpack_from("<H", self.buf, b + 30)[0]
            out.append(dict(name=self.s(name), ret=ret, pstart=pstart, pcount=pcount))
        return out

    def params(self):
        n = self.params_size // PARAM_SZ
        return [struct.unpack_from("<iii", self.buf, self.params_off + i * PARAM_SZ)
                for i in range(n)]

    def images(self):
        n = self.images_size // IMAGE_SZ
        out = []
        for i in range(n):
            b = self.images_off + i * IMAGE_SZ
            name = struct.unpack_from("<i", self.buf, b)[0]
            tstart = struct.unpack_from("<i", self.buf, b + 8)[0]
            tcount = struct.unpack_from("<i", self.buf, b + 12)[0]
            out.append((self.s(name), tstart, tcount))
        return out


class Elf:
    def __init__(self, path):
        self.buf = open(path, "rb").read()
        if self.buf[:4] != b"\x7fELF":
            raise SystemExit("not ELF")
        self.is64 = self.buf[4] == 2
        self.sections = []
        if self.is64:
            shoff = struct.unpack_from("<Q", self.buf, 0x28)[0]
            shentsize, shnum = struct.unpack_from("<HH", self.buf, 0x3A)
            for i in range(shnum):
                b = shoff + i * shentsize
                name, _t, _f, addr, off, size = struct.unpack_from("<IIQQQQ", self.buf, b)
                self.sections.append((name, addr, off, size))
        else:
            shoff = struct.unpack_from("<I", self.buf, 0x20)[0]
            shentsize, shnum = struct.unpack_from("<HH", self.buf, 0x2E)
            for i in range(shnum):
                b = shoff + i * shentsize
                name, _t, _f, addr, off, size = struct.unpack_from("<IIIIII", self.buf, b)
                self.sections.append((name, addr, off, size))

    def find(self, needle):
        for name, addr, off, size in self.sections:
            if needle in (".data.rel.ro", ".data", ".rodata", ".bss"):
                if addr is None or size == 0:
                    continue
                blob = self.buf[off:off + size]
                pos = blob.find(needle)
                if pos >= 0:
                    return addr + pos, off + pos
        return None

    def ptr_size(self):
        return 8 if self.is64 else 4

    def read_ptr(self, file_off):
        if self.is64:
            return struct.unpack_from("<Q", self.buf, file_off)[0]
        return struct.unpack_from("<I", self.buf, file_off)[0]

    def vaddr_to_off(self, vaddr):
        for _name, addr, off, size in self.sections:
            if addr and addr <= vaddr < addr + size:
                return off + (vaddr - addr)
        return None


def find_registration(elf, typedef_count):
    """Locate Il2CppMetadataRegistration by matching typeDefinitionsSizesCount.

    v24 layout: pair0 genericClasses, pair1 genericInsts, pair2 genericMethodTable,
    pair3 types, pair4 methodSpecs, pair5 fieldOffsets, pair6 typeDefinitionsSizes.
    """
    needle = struct.pack("<i", typedef_count)
    hits = []
    for _name, addr, off, size in elf.sections:
        if addr is None or size == 0:
            continue
        blob = elf.buf[off:off + size]
        start = 0
        while True:
            pos = blob.find(needle, start)
            if pos < 0:
                break
            start = pos + 1
            base = off + pos - 6 * 2 * elf.ptr_size()
            if base < off:
                continue
            types_count = elf.read_ptr(base + 3 * 2 * elf.ptr_size())
            types_ptr = elf.read_ptr(base + 3 * 2 * elf.ptr_size() + elf.ptr_size())
            if 1000 < types_count < 5_000_000:
                hits.append((base, types_count, types_ptr))
    return hits


def resolve_types(elf, types_count, types_ptr):
    """Return list of (attrs, type_enum, klass_index) per type index."""
    arr_off = elf.vaddr_to_off(types_ptr)
    if arr_off is None:
        return None
    out = []
    for i in range(types_count):
        p = elf.read_ptr(arr_off + i * elf.ptr_size())
        off = elf.vaddr_to_off(p)
        if off is None:
            out.append(None)
            continue
        if elf.is64:
            _union = struct.unpack_from("<Q", elf.buf, off)[0]
            attrs, tenum, num_mods, byref, pinned = struct.unpack_from("<HBBBB", elf.buf, off + 8)
        else:
            _union = struct.unpack_from("<I", elf.buf, off)[0]
            attrs, tenum, num_mods, byref, pinned = struct.unpack_from("<HBBBB", elf.buf, off + 4)
        out.append((tenum, _union, byref))
    return out


def main():
    meta_path = sys.argv[1] if len(sys.argv) > 1 else \
        r"base_apk_re/extracted/assets/bin/Data/Managed/Metadata/global-metadata.dat"
    bin_path = sys.argv[2] if len(sys.argv) > 2 else \
        r"base_apk_re/extracted/lib/arm64-v8a/libil2cpp.so"
    out_path = sys.argv[3] if len(sys.argv) > 3 else r"base_apk_re/dump.cs"

    md = Metadata(meta_path)
    elf = Elf(bin_path)

    typedefs = md.typedefs()
    fields = md.fields()
    methods = md.methods()
    params = md.params()
    images = md.images()

    # A real registration resolves (nearly) every Il2CppType entry; false positives
    # from data sections resolve almost none. Pick the best candidate.
    types = None
    best = 0
    for _base, tcount, tptr in find_registration(elf, len(typedefs)):
        cand = resolve_types(elf, tcount, tptr)
        if not cand:
            continue
        ok = sum(1 for t in cand if t)
        if ok > best:
            best, types = ok, cand
    if best < len(typedefs):
        print(f"warning: only {best} type entries resolved")

    def type_name(tidx, depth=0):
        if types is None or tidx < 0 or tidx >= len(types) or types[tidx] is None:
            return "nint"
        tenum, union, byref = types[tidx]
        if tenum in PRIMITIVES:
            base = PRIMITIVES[tenum]
        elif tenum in (TYPE_CLASS, TYPE_VALUETYPE, TYPE_OBJECT):
            if tenum == TYPE_OBJECT:
                base = "object"
            elif 0 <= union < len(typedefs):
                td = typedefs[union]
                base = (td["ns"] + "." if td["ns"] else "") + td["name"]
            else:
                base = "nint"
        elif tenum == TYPE_SZARRAY and depth < 3:
            base = type_name(union, depth + 1) + "[]"
        elif tenum == TYPE_PTR and depth < 3:
            base = type_name(union, depth + 1) + "*"
        elif tenum == TYPE_ARRAY and depth < 3:
            base = type_name(union, depth + 1) + "[]"
        elif tenum in (TYPE_VAR, TYPE_MVAR):
            base = "T"
        elif tenum == TYPE_GENERICINST and depth < 3:
            base = type_name(union, depth + 1)
        else:
            base = "nint"
        return base + ("&" if byref else "")

    lines = []
    lines.append("// Image 0: Assembly-CSharp.dll - Generated IL2CPP C# Dump")
    lines.append(f"// IL2CPP Metadata Version: {md.version}")
    lines.append("// Target Game: Modern Warships v0.43.4")
    lines.append(f"// Types: {len(typedefs)}  Fields: {len(fields)}  Methods: {len(methods)}")
    lines.append(f"// Type resolution: {'enabled' if types else 'unavailable (binary registration not found)'}")
    lines.append("")

    image_of = {}
    for iname, tstart, tcount in images:
        for i in range(tstart, tstart + tcount):
            image_of[i] = iname

    current_image = None
    for td in typedefs:
        img = image_of.get(td["idx"])
        if img != current_image:
            current_image = img
            lines.append("")
            lines.append(f"// Image {img}: {img}")
            lines.append("")

        if td["ns"]:
            lines.append(f"namespace {td['ns']} {{")
        indent = "  " if td["ns"] else ""

        parent = ""
        if types is not None and 0 <= td["parent"] < len(types) and types[td["parent"]] is not None:
            ptenum, punion, _pbyref = types[td["parent"]]
            if ptenum in (TYPE_CLASS, TYPE_VALUETYPE) and 0 <= punion < len(typedefs):
                ptd = typedefs[punion]
                if ptd["idx"] != td["idx"]:
                    parent = " : " + ((ptd["ns"] + ".") if ptd["ns"] else "") + ptd["name"]
            elif ptenum == TYPE_GENERICINST:
                parent = " : " + type_name(td["parent"])

        lines.append(f"{indent}// Namespace: {td['ns']}")
        lines.append(f"{indent}public class {td['name']}{parent}")
        lines.append(f"{indent}{{")

        for fi in range(td["fstart"], td["fstart"] + td["fcount"]):
            if fi >= len(fields):
                break
            _nidx, tidx, _tok = fields[fi]
            fname = md.s(_nidx)
            lines.append(f"{indent}  // 0x{tidx:X}")
            lines.append(f"{indent}  public {type_name(tidx)} {fname}; // 0x{tidx:X}")

        for mi in range(td["mstart"], td["mstart"] + td["mcount"]):
            if mi >= len(methods):
                break
            m = methods[mi]
            plist = []
            for pi in range(m["pstart"], m["pstart"] + m["pcount"]):
                if 0 <= pi < len(params):
                    pn, _pt, pty = params[pi]
                    plist.append(f"{type_name(pty)} {md.s(pn)}")
            lines.append(f"{indent}  // RVA: 0x0 Offset: 0x0 VA: 0x0")
            lines.append(f"{indent}  public {type_name(m['ret'])} {m['name']}({', '.join(plist)}) {{ }}")

        lines.append(f"{indent}}}")
        if td["ns"]:
            lines.append("}")

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"types={len(typedefs)} resolved={bool(types)} -> {out_path}")


if __name__ == "__main__":
    main()
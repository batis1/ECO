"""Build the archive-reader subset from pinned CLP sources, with a local toolchain."""
import os
from pathlib import Path
import subprocess
import sys

src, deps, out = [Path(p).resolve() for p in sys.argv[1:4]]
core = src / "components/core/src"
base = Path(__file__).resolve().parent
out.mkdir(exist_ok=True)
lib = deps/"usr/lib/x86_64-linux-gnu"
gpp = deps/"usr/bin/x86_64-linux-gnu-g++-13"
flags = (f"-std=c++20 -O2 -DNDEBUG -ffunction-sections -fdata-sections -DUSE_ZSTD_COMPRESSION=1 "
         f"-DSOURCE_PATH_SIZE=0 -DSPDLOG_FMT_EXTERNAL -I{core} -I{core}/clp -I{deps}/ystdlib/src "
         f"-I{deps}/simdjson/singleheader -isystem {deps}/usr/include -isystem {deps}/usr/include/x86_64-linux-gnu")
cxx = f"{gpp} -B/usr/lib/gcc/x86_64-linux-gnu/13/"
libs = (f"-L{lib} -Wl,--gc-sections -Wl,-rpath,{lib} -Wl,-rpath-link,{lib} "
        "-lfmt -l:libzstd.a -l:libabsl_raw_hash_set.a -l:libabsl_hash.a "
        "-l:libabsl_city.a -l:libabsl_low_level_hash.a -l:libboost_url.a -pthread")
sources = [core/"clp_s"/(name+".cpp") for name in """
ArchiveReader ArchiveReaderAdaptor ColumnReader DictionaryEntry FloatFormatEncoding PackedStreamReader
ReaderUtils Schema SchemaReader SchemaTree TimestampDictionaryReader TimestampEntry TimestampPattern
search/ast/SearchUtils
Utils InputConfig FileReader ZstdDecompressor timestamp_parser/ErrorCode timestamp_parser/TimestampParser
""".split()]
sources += [core/"clp"/(name+".cpp") for name in """
BufferReader FileDescriptor FileReader ReaderInterface ReadOnlyMemoryMappedFile
BoundedReader EncodedVariableInterpreter
ir/parsing string_utils/string_utils
""".split()]
sources.append(deps/"simdjson/singleheader/simdjson.cpp")
objects=[]
lines = ["rule compile", f"  command = {cxx} {flags} $extra -MMD -MF $out.d -c $in -o $out",
         "  deps = gcc","  depfile = $out.d","rule link",f"  command = {cxx} $in {libs} -o $out"]
for path in sources:
    obj = path.parent.name+"_"+path.stem+".o"
    objects.append(obj)
    lines.append(f"build {obj}: compile {path}")
    if path.name == "TimestampParser.cpp":
        lines.append("  extra = -std=gnu++20")
if (base/"Triage.cpp").exists():
    for filename in ("Triage.hpp","Triage.cpp","main.cpp"):
        local = core/"clp_s"/filename if filename!="main.cpp" else out/filename
        data = (base/filename).read_bytes()
        if not local.exists() or local.read_bytes()!=data:
            local.write_bytes(data)
        if filename.endswith(".hpp"):
            continue
        lines.append(f"build {filename}.o: compile {local}")
        lines.append("  extra = -O3 -march=native")
        objects.append(filename+".o")
    lines.append("build triage: link "+" ".join(objects))
    if (base/"query.cpp").exists():
        query=out/"query.cpp"
        data=(base/"query.cpp").read_bytes()
        if not query.exists() or query.read_bytes()!=data:
            query.write_bytes(data)
        lines.append("build query.o: compile query.cpp")
        lines.append("  extra = -O3 -march=native")
        lines.append("build at-query: link "+" ".join(objects[:-1])+" query.o")
(out/"build.ninja").write_text("\n".join(lines)+"\n")
with (out/"build.log").open("w") as f:
    code=subprocess.call([deps/"usr/bin/ninja","-C",out,"-j3","-k0"],stdout=f,stderr=subprocess.STDOUT)
print((out/"build.log").read_text()[-1300:])
sys.exit(code)

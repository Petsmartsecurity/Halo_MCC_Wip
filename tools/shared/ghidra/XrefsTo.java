// Headless Ghidra script: list every function that references each target (RVA of a global or function).
//   args: <rva_hex>[:<rva_hex>...]
//@category halo-ap
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.symbol.Reference;
import java.util.TreeMap;

public class XrefsTo extends GhidraScript {
    @Override
    public void run() throws Exception {
        Address base = currentProgram.getImageBase();
        for (String rvaHex : getScriptArgs()[0].split("[:,]")) {
            Address t = base.add(Long.parseLong(rvaHex.replace("0x", ""), 16));
            TreeMap<Long, String> funcs = new TreeMap<>();
            for (Reference r : getReferencesTo(t)) {
                Function f = getFunctionContaining(r.getFromAddress());
                long fr = f == null ? -1 : f.getEntryPoint().subtract(base);
                String kind = r.getReferenceType().toString();
                funcs.merge(fr, kind + "@0x" + Long.toHexString(r.getFromAddress().subtract(base)), (a, b) -> a + " " + b);
            }
            println("=== XREFS to 0x" + rvaHex.replace("0x", "") + " : " + funcs.size() + " functions");
            for (var e : funcs.entrySet())
                println("XREF fn 0x" + Long.toHexString(e.getKey()) + "  " + e.getValue());
        }
    }
}

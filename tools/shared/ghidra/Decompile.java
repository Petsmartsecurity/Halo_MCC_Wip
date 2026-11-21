// Headless Ghidra script (run against an analyzed project with -process -noanalysis -readOnly):
// decompile the function containing each RVA, print the C, its callees (RVA + name) and its callers.
//   args: <rva_hex>[:<rva_hex>...]     (':' because analyzeHeadless is a .bat and cmd splits on commas)
//@category halo-ap
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.symbol.Reference;

public class Decompile extends GhidraScript {
    @Override
    public void run() throws Exception {
        Address base = currentProgram.getImageBase();
        DecompInterface di = new DecompInterface();
        di.openProgram(currentProgram);
        for (String rvaHex : getScriptArgs()[0].split("[:,]")) {
            Address a = base.add(Long.parseLong(rvaHex.replace("0x", ""), 16));
            Function f = getFunctionContaining(a);
            if (f == null) { println("=== no function at " + rvaHex); continue; }
            println("=== FUNC rva 0x" + Long.toHexString(f.getEntryPoint().subtract(base)) + " " + f.getName()
                + " size " + f.getBody().getNumAddresses());
            DecompileResults r = di.decompileFunction(f, 120, monitor);
            String c = r.decompileCompleted() ? r.getDecompiledFunction().getC() : ("decompile failed: " + r.getErrorMessage());
            for (String line : c.split("\n")) if (!line.isBlank()) println("C| " + line);
            for (Function callee : f.getCalledFunctions(monitor))
                println("CALLS 0x" + Long.toHexString(callee.getEntryPoint().subtract(base)) + " " + callee.getName());
            int n = 0;
            for (Reference ref : getReferencesTo(f.getEntryPoint())) {
                Function caller = getFunctionContaining(ref.getFromAddress());
                if (caller != null && n++ < 25)
                    println("CALLER 0x" + Long.toHexString(caller.getEntryPoint().subtract(base)) + " " + caller.getName()
                        + " @0x" + Long.toHexString(ref.getFromAddress().subtract(base)));
            }
        }
        di.dispose();
    }
}

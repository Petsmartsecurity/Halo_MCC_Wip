// Headless Ghidra script (read-only): list instructions whose operand carries a given scalar/displacement (e.g. engine+0xC30).
//   args: <hex>[:<hex>...]   prints "rva  function  instruction"
//@category halo-ap
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.*;
import ghidra.program.model.scalar.Scalar;
import java.util.HashSet;
public class ScanDisp extends GhidraScript {
    @Override
    public void run() throws Exception {
        Address base = currentProgram.getImageBase();
        HashSet<Long> want = new HashSet<>();
        for (String s : getScriptArgs()[0].split("[:,]")) want.add(Long.parseLong(s.replace("0x", ""), 16));
        InstructionIterator it = currentProgram.getListing().getInstructions(true);
        while (it.hasNext()) {
            Instruction i = it.next();
            boolean hit = false;
            for (int op = 0; op < i.getNumOperands() && !hit; op++)
                for (Object o : i.getOpObjects(op))
                    if (o instanceof Scalar && want.contains(((Scalar) o).getUnsignedValue())) { hit = true; break; }
            if (!hit) continue;
            Function f = getFunctionContaining(i.getAddress());
            long fr = f == null ? -1 : f.getEntryPoint().subtract(base);
            println(String.format("0x%x  fn 0x%x  %s", i.getAddress().subtract(base), fr, i.toString()));
        }
    }
}

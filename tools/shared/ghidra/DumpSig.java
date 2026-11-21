// Headless Ghidra script: disassemble N instructions at each RVA and print a signature that wildcards only the
// operand bytes that move between builds (anything carrying an address reference, relative branch/call target or
// RIP-relative displacement). Read-only: run with -noanalysis -readOnly.
//   args: <count> <rva_hex>[,<rva_hex>...]
// Output lines:  RVA <rva> | <bytes with ? wildcards>   followed by one INS line per instruction.
//@category halo-ap
import ghidra.app.script.GhidraScript;
import ghidra.app.cmd.disassemble.DisassembleCommand;
import ghidra.program.model.address.Address;
import ghidra.program.model.address.AddressSet;
import ghidra.program.model.lang.InstructionPrototype;
import ghidra.program.model.lang.OperandType;
import ghidra.program.model.lang.Register;
import ghidra.program.model.listing.Instruction;

public class DumpSig extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] a = getScriptArgs();
        int count = Integer.parseInt(a[0]);
        Address base = currentProgram.getImageBase();
        // ':' separated: analyzeHeadless is a .bat and cmd.exe splits arguments on commas
        for (String rvaHex : a[1].split("[:,]")) {
            long rva = Long.parseLong(rvaHex.replace("0x", ""), 16);
            Address start = base.add(rva);
            new DisassembleCommand(new AddressSet(start, start.add(count * 15L)), null, true).applyTo(currentProgram, monitor);
            StringBuilder sig = new StringBuilder();
            StringBuilder ins = new StringBuilder();
            Instruction in = getInstructionAt(start);
            for (int n = 0; n < count && in != null; n++) {
                byte[] b = in.getBytes();
                boolean[] wild = new boolean[b.length];
                InstructionPrototype p = in.getPrototype();
                for (int op = 0; op < in.getNumOperands(); op++) {
                    int t = in.getOperandType(op);
                    boolean moves = OperandType.isAddress(t) || OperandType.isRelative(t)
                        || in.getOperandReferences(op).length > 0;
                    // -noanalysis creates no references, so also catch RIP-relative memory operands directly
                    // resolves RIP-relative [disp32] operands; ignore stack/register-space addresses like [RSP+8]
                    Address opAddr = in.getAddress(op);
                    if (opAddr != null && opAddr.isMemoryAddress() && currentProgram.getMemory().contains(opAddr)) moves = true;
                    // LEA reg,[rip+disp] renders as "[0x18...]" with no Address object: any bracketed absolute
                    // inside the image can only be RIP-relative on x86-64 (no abs64 ModRM form exists)
                    java.util.regex.Matcher mm = java.util.regex.Pattern.compile("\\[0x([0-9a-fA-F]+)\\]")
                        .matcher(in.getDefaultOperandRepresentation(op));
                    if (mm.find()) {
                        long v = Long.parseUnsignedLong(mm.group(1), 16);
                        if (currentProgram.getMemory().contains(base.getNewAddress(v))) moves = true;
                    }
                    for (Object o : in.getOpObjects(op)) {
                        if (o instanceof Address) moves = true;
                        if (o instanceof Register && ((Register) o).getName().equalsIgnoreCase("RIP")) moves = true;
                    }
                    if (!moves) continue;
                    byte[] m = p.getOperandValueMask(op).getBytes();
                    for (int i = 0; i < Math.min(m.length, b.length); i++) if (m[i] != 0) wild[i] = true;
                }
                for (int i = 0; i < b.length; i++) sig.append(wild[i] ? "?" : String.format("%02X", b[i] & 0xff)).append(' ');
                ins.append("INS 0x" + Long.toHexString(in.getAddress().subtract(base)) + "  " + in.toString() + "\n");
                in = in.getNext();
            }
            println("RVA 0x" + Long.toHexString(rva) + " | " + sig.toString().trim());
            for (String line : ins.toString().split("\n")) println(line);
        }
    }
}

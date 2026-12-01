import ghidra.GhidraApplicationLayout;
import ghidra.framework.Application;
import ghidra.framework.HeadlessGhidraApplicationConfiguration;
import ghidra.program.database.ProgramDB;
import ghidra.program.model.address.*;
import ghidra.program.model.lang.*;
import ghidra.program.model.symbol.*;
import ghidra.program.util.DefaultLanguageService;
import ghidra.program.model.listing.*;
import ghidra.program.model.mem.*;
import ghidra.app.plugin.core.analysis.AutoAnalysisManager;
import ghidra.app.cmd.disassemble.DisassembleCommand;
import ghidra.app.cmd.function.CreateFunctionCmd;
import ghidra.app.decompiler.*;
import ghidra.util.task.TaskMonitor;
import java.io.*;
import java.math.BigInteger;
import java.nio.*;
import java.nio.file.*;
import java.util.*;

/** args: ais_image entries.txt outPrefix B14hex */
public class C6Ais implements ghidra.GhidraLaunchable {
  ProgramDB p;
  Address ad(long v) { return p.getAddressFactory().getDefaultAddressSpace().getAddress(v); }

  public void launch(GhidraApplicationLayout layout, String[] a) throws Exception {
    Application.initializeApplication(layout, new HeadlessGhidraApplicationConfiguration());
    Language lang = DefaultLanguageService.getLanguageService().getLanguage(new LanguageID("C6000:LE:32:default"));
    Object consumer = new Object();
    p = new ProgramDB("ms60", lang, lang.getDefaultCompilerSpec(), consumer);
    int tx = p.startTransaction("load");
    byte[] d = Files.readAllBytes(Paths.get(a[0]));
    ByteBuffer b = ByteBuffer.wrap(d).order(ByteOrder.LITTLE_ENDIAN);
    if (b.getInt() != 0x41504954) throw new IOException("no AIS magic");
    int blocks = 0; long entry = 0, codeLo = 0, codeHi = 0;
    while (b.hasRemaining()) {
      int op = b.getInt();
      if (op == 0x58535963) continue;
      if (op == 0x5853590d) { int n = b.getInt() >>> 16; b.position(b.position() + 4 * n); continue; }
      if (op == 0x58535901) {
        long addr = b.getInt() & 0xffffffffL; int size = b.getInt();
        MemoryBlock m = p.getMemory().createInitializedBlock("ais" + blocks, ad(addr),
            new ByteArrayInputStream(d, b.position(), size), size, TaskMonitor.DUMMY, false);
        m.setRead(true); m.setWrite(true);
        if (size > 0x80000) { m.setExecute(true); m.setWrite(false); codeLo = addr; codeHi = addr + size - 1; }
        b.position(b.position() + ((size + 3) & ~3)); blocks++; continue;
      }
      if (op == 0x58535906) { entry = b.getInt() & 0xffffffffL; break; }
      throw new IOException(String.format("unknown AIS opcode %08x", op));
    }
    Register b14 = p.getProgramContext().getRegister("B14");
    p.getProgramContext().setValue(b14, ad(codeLo), ad(codeHi), new BigInteger(a[3], 16));
    // AMR is 0 (linear addressing) in compiler-generated code; lets the decompiler fold circular-mode paths
    p.getProgramContext().setValue(p.getProgramContext().getRegister("AMR"), ad(codeLo), ad(codeHi), BigInteger.ZERO);
    List<Address> entries = new ArrayList<>();
    for (String l : Files.readAllLines(Paths.get(a[1]))) if (!l.isBlank()) entries.add(ad(Long.parseUnsignedLong(l.trim(), 16)));
    for (Address e : entries) p.getSymbolTable().addExternalEntryPoint(e);
    p.endTransaction(tx, true);
    System.out.println("BLOCKS " + blocks + " ENTRY " + Long.toHexString(entry) + " entries " + entries.size());

    AutoAnalysisManager mgr = AutoAnalysisManager.getAnalysisManager(p);
    analyze(mgr);
    int t = p.startTransaction("entries");
    for (Address e : entries) if (p.getListing().getInstructionAt(e) == null) new DisassembleCommand(e, null, true).applyTo(p, TaskMonitor.DUMMY);
    p.endTransaction(t, true);
    analyze(mgr);
    int prev = 0;
    for (int round = 0; round < 12; round++) {
      List<Address> todo = new ArrayList<>();
      for (Instruction i : p.getListing().getInstructions(true)) {
        Address ft = i.getFallThrough();
        if (ft != null && p.getMemory().contains(ft) && p.getListing().getInstructionAt(ft) == null) todo.add(ft);
        for (Reference r : i.getReferencesFrom()) {
          Address x = r.getToAddress();
          if (r.getReferenceType().isFlow() && x.isMemoryAddress() && p.getMemory().contains(x) && p.getListing().getInstructionAt(x) == null) todo.add(x);
        }
      }
      int tr = p.startTransaction("round");
      for (Address x : todo) if (p.getListing().getInstructionAt(x) == null) new DisassembleCommand(x, null, true).applyTo(p, TaskMonitor.DUMMY);
      p.endTransaction(tr, true);
      analyze(mgr);
      int cnt = count();
      System.out.println("ROUND " + round + " todo=" + todo.size() + " instr=" + cnt);
      if (todo.isEmpty() || cnt - prev < 30) break;
      prev = cnt;
    }
    int tf = p.startTransaction("funcs");
    for (Address e : entries)
      if (p.getListing().getInstructionAt(e) != null && p.getFunctionManager().getFunctionContaining(e) == null)
        new CreateFunctionCmd(e).applyTo(p, TaskMonitor.DUMMY);
    p.endTransaction(tf, true);
    System.out.println("INSTRUCTIONS " + count() + " FUNCTIONS " + p.getFunctionManager().getFunctionCount());

    try (PrintWriter w = new PrintWriter(a[2] + ".lst", "UTF-8")) {
      for (Function f : p.getListing().getFunctions(true)) w.println("FUNC " + f.getEntryPoint() + " " + f.getName() + " size=" + f.getBody().getNumAddresses());
      for (Instruction i : p.getListing().getInstructions(true)) w.println(i.getAddress() + "  " + i);
    }
    int errs = 0;
    try (PrintWriter w = new PrintWriter(a[2] + ".bm", "UTF-8")) {
      for (Iterator<Bookmark> it = p.getBookmarkManager().getBookmarksIterator("Error"); it.hasNext(); errs++) {
        Bookmark k = it.next(); w.println(k.getAddress() + " " + k.getCategory() + " " + k.getComment());
      }
    }
    System.out.println("ERROR_BOOKMARKS " + errs);

    DecompInterface di = new DecompInterface();
    di.openProgram(p);
    int done = 0, failed = 0;
    try (PrintWriter w = new PrintWriter(a[2] + ".c", "UTF-8")) {
      for (Function f : p.getListing().getFunctions(true)) {
        StringBuilder callers = new StringBuilder();
        for (Reference r : p.getReferenceManager().getReferencesTo(f.getEntryPoint())) callers.append(' ').append(r.getFromAddress());
        w.println("//===== " + f.getName() + " @ " + f.getEntryPoint() + " size=" + f.getBody().getNumAddresses());
        w.println("// refs-from:" + callers);
        DecompileResults res = di.decompileFunction(f, 45, TaskMonitor.DUMMY);
        if (res.decompileCompleted()) w.println(res.getDecompiledFunction().getC());
        else { w.println("// DECOMPILE FAILED: " + res.getErrorMessage()); failed++; }
        w.flush();
        if (++done % 250 == 0) System.out.println("DECOMP " + done + " failed=" + failed);
      }
    }
    di.dispose();
    System.out.println("DONE decompiled=" + done + " failed=" + failed);
    p.release(consumer);
  }

  void analyze(AutoAnalysisManager mgr) {
    int t = p.startTransaction("analyze");
    mgr.initializeOptions();
    mgr.reAnalyzeAll(null);
    mgr.startAnalysis(TaskMonitor.DUMMY);
    p.endTransaction(t, true);
  }

  int count() {
    int c = 0;
    for (InstructionIterator it = p.getListing().getInstructions(true); it.hasNext(); it.next()) c++;
    return c;
  }
}

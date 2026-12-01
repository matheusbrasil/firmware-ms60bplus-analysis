import ghidra.GhidraApplicationLayout;
import ghidra.framework.Application;
import ghidra.framework.HeadlessGhidraApplicationConfiguration;
import ghidra.program.database.ProgramDB;
import ghidra.program.model.address.*;
import ghidra.program.model.lang.*;
import ghidra.program.util.DefaultLanguageService;
import ghidra.program.model.listing.*;
import ghidra.program.model.mem.*;
import ghidra.app.plugin.core.analysis.AutoAnalysisManager;
import ghidra.util.task.TaskMonitor;
import ghidra.framework.store.db.*;
import java.io.*;
import java.nio.file.*;
import java.util.*;

public class C6Import implements ghidra.GhidraLaunchable {
  public void launch(GhidraApplicationLayout layout, String[] a) throws Exception {
    String img=a[0], entries=a[1], out=a[2]; long base=Long.parseUnsignedLong(a[3],16);
    Application.initializeApplication(layout, new HeadlessGhidraApplicationConfiguration());
    Language lang = DefaultLanguageService.getLanguageService().getLanguage(new LanguageID("C6000:LE:32:default"));
    CompilerSpec cs = lang.getDefaultCompilerSpec();
    Object consumer = new Object();
    ProgramDB p = new ProgramDB("ms60", lang, cs, consumer);
    int tx = p.startTransaction("load");
    byte[] data = Files.readAllBytes(Paths.get(img));
    Address start = p.getAddressFactory().getDefaultAddressSpace().getAddress(base);
    MemoryBlock blk = p.getMemory().createInitializedBlock("main", start, new ByteArrayInputStream(data), data.length, TaskMonitor.DUMMY, false);
    blk.setRead(true); blk.setWrite(true); blk.setExecute(true);
    int n=0;
    for (String l : Files.readAllLines(Paths.get(entries))) {
      l=l.trim(); if(l.isEmpty()) continue;
      Address ad = p.getAddressFactory().getDefaultAddressSpace().getAddress(Long.parseUnsignedLong(l,16));
      if (p.getMemory().contains(ad)) { p.getSymbolTable().addExternalEntryPoint(ad); n++; }
    }
    p.endTransaction(tx, true);
    System.out.println("ENTRIES " + n);
    AutoAnalysisManager mgr = AutoAnalysisManager.getAnalysisManager(p);
    int tx2 = p.startTransaction("analyze");
    ghidra.framework.options.Options ao = p.getOptions(Program.ANALYSIS_PROPERTIES);
    for (String nm : new String[]{"ASCII Strings","Create Address Tables","Embedded Media","Apply Data Archives","Decompiler Switch Analysis","Non-Returning Functions - Discovered","Data Reference","Stack","Function Start Search","Shared Return Calls"}) {
      try { ao.setBoolean(nm, false); } catch (Exception ex) { System.out.println("OPT? " + nm); }
    }
    mgr.initializeOptions();
    mgr.reAnalyzeAll(null);
    mgr.startAnalysis(TaskMonitor.DUMMY);
    p.endTransaction(tx2, true);
    int tx3 = p.startTransaction("disasm");
    int okc=0, bad=0;
    for (String l : Files.readAllLines(Paths.get(entries))) {
      l=l.trim(); if(l.isEmpty()) continue;
      Address ad = p.getAddressFactory().getDefaultAddressSpace().getAddress(Long.parseUnsignedLong(l,16));
      if (p.getListing().getInstructionAt(ad)==null) {
        ghidra.app.cmd.disassemble.DisassembleCommand dc = new ghidra.app.cmd.disassemble.DisassembleCommand(ad, null, true);
        if (dc.applyTo(p, TaskMonitor.DUMMY)) okc++; else bad++;
      }
    }
    System.out.println("DISASM ok=" + okc + " bad=" + bad);
    p.endTransaction(tx3, true);
    int tx4 = p.startTransaction("analyze2");
    mgr.reAnalyzeAll(null);
    mgr.startAnalysis(TaskMonitor.DUMMY);
    p.endTransaction(tx4, true);
    int prevCnt=0;
    for (int round=0; round<40; round++) {
      int txr = p.startTransaction("round"+round);
      int added=0;
      List<Address> todo = new ArrayList<>();
      for (Instruction i : p.getListing().getInstructions(true)) {
        Address ft = i.getFallThrough();
        if (ft != null && p.getMemory().contains(ft) && p.getListing().getInstructionAt(ft)==null) todo.add(ft);
        for (ghidra.program.model.symbol.Reference r : i.getReferencesFrom()) {
          if (r.getReferenceType().isFlow()) { Address t=r.getToAddress(); if (t.isMemoryAddress() && p.getMemory().contains(t) && p.getListing().getInstructionAt(t)==null) todo.add(t); }
        }
      }
      for (Address ad : todo) {
        if (p.getListing().getInstructionAt(ad)!=null) continue;
        if (new ghidra.app.cmd.disassemble.DisassembleCommand(ad, null, true).applyTo(p, TaskMonitor.DUMMY)) added++;
      }
      mgr.reAnalyzeAll(null);
      mgr.startAnalysis(TaskMonitor.DUMMY);
      p.endTransaction(txr, true);
      int cnt=0; for (InstructionIterator it = p.getListing().getInstructions(true); it.hasNext(); it.next()) cnt++;
      System.out.println("ROUND " + round + " todo=" + todo.size() + " cmdok=" + added + " instr=" + cnt);
      if (todo.isEmpty() || cnt - prevCnt < 30) break;
      prevCnt = cnt;
    }
    try (PrintWriter w = new PrintWriter(out + ".diag")) {
      int k=0;
      for (Instruction i : p.getListing().getInstructions(true)) {
        Address ft = i.getFallThrough();
        if (ft != null && p.getMemory().contains(ft) && p.getListing().getInstructionAt(ft)==null) {
          if (k++ >= 25) break;
          ghidra.app.cmd.disassemble.DisassembleCommand dc = new ghidra.app.cmd.disassemble.DisassembleCommand(ft, null, true);
          int t5 = p.startTransaction("d");
          boolean ok = dc.applyTo(p, TaskMonitor.DUMMY);
          p.endTransaction(t5, true);
          byte[] b = new byte[32]; p.getMemory().getBytes(ft.subtract(ft.getOffset() & 0x1f), b);
          StringBuilder sb = new StringBuilder(); for (byte x : b) sb.append(String.format("%02x", x));
          w.println("STALL after " + i.getAddress() + " " + i + " ft=" + ft + " ok=" + ok + " msg=" + dc.getStatusMsg() + " instrAtFt=" + p.getListing().getInstructionAt(ft) + " cu=" + p.getListing().getCodeUnitContaining(ft) + " cuClass=" + (p.getListing().getCodeUnitContaining(ft)==null?"null":p.getListing().getCodeUnitContaining(ft).getClass().getSimpleName()) + " cuAddr=" + (p.getListing().getCodeUnitContaining(ft)==null?"":p.getListing().getCodeUnitContaining(ft).getMinAddress()) + " pkt32=" + sb);
        }
      }
    }
    Listing li = p.getListing();
    int ins=0, fn=0, undef=0;
    for (InstructionIterator it = li.getInstructions(true); it.hasNext(); it.next()) ins++;
    for (FunctionIterator it = li.getFunctions(true); it.hasNext(); it.next()) fn++;
    System.out.println("INSTRUCTIONS " + ins + " FUNCTIONS " + fn + " BYTES " + data.length);
    try (PrintWriter w = new PrintWriter(out)) {
      for (Function f : li.getFunctions(true)) {
        w.println("FUNC " + f.getEntryPoint() + " " + f.getName() + " size=" + f.getBody().getNumAddresses());
      }
      for (Instruction i : li.getInstructions(true)) w.println(i.getAddress() + "  " + i);
    }
    try (PrintWriter w = new PrintWriter(out + ".bm")) {
      int c=0;
      for (java.util.Iterator<ghidra.program.model.listing.Bookmark> it = p.getBookmarkManager().getBookmarksIterator(); it.hasNext() && c<200; c++) { ghidra.program.model.listing.Bookmark b = it.next(); w.println(b.getAddress()+" "+b.getTypeString()+" "+b.getCategory()+" "+b.getComment()); }
    }
    p.release(consumer);
    System.out.println("DONE");
  }
}

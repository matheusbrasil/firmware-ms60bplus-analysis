// @category C6000
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import java.nio.file.*;
public class AddEntries extends GhidraScript {
	@Override protected void run() throws Exception {
		String[] a = getScriptArgs();
		int n = 0;
		for (String l : Files.readAllLines(Paths.get(a[0]))) {
			l = l.trim(); if (l.isEmpty()) continue;
			Address ad = toAddr(Long.parseUnsignedLong(l, 16));
			if (ad != null && currentProgram.getMemory().contains(ad)) { currentProgram.getSymbolTable().addExternalEntryPoint(ad); n++; }
		}
		println("ENTRIES_ADDED " + n);
	}
}

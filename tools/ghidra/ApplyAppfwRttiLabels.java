// ApplyAppfwRttiLabels.java
// Run from Ghidra's Script Manager with one script argument: the TSV manifest.
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.symbol.SourceType;
import java.io.BufferedReader;
import java.io.FileReader;

public class ApplyAppfwRttiLabels extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length != 1) {
            throw new IllegalArgumentException("usage: ApplyAppfwRttiLabels <manifest.tsv>");
        }
        int functions = 0;
        int vtables = 0;
        int slots = 0;
        int missing = 0;
        try (BufferedReader reader = new BufferedReader(new FileReader(args[0]))) {
            String line;
            boolean header = true;
            while ((line = reader.readLine()) != null) {
                if (header) {
                    header = false;
                    continue;
                }
                if (line.isEmpty()) {
                    continue;
                }
                String[] fields = line.split("\\t", -1);
                if (fields.length < 4) {
                    printerr("skip malformed manifest row: " + line);
                    continue;
                }
                String kind = fields[0];
                Address address = toAddr(parseAddress(fields[1]));
                String name = fields[2];
                String comment = fields[3];
                if ("FUNCTION".equals(kind)) {
                    Function function = getFunctionAt(address);
                    if (function == null) {
                        function = createFunction(address, name);
                    }
                    if (function == null) {
                        missing++;
                        continue;
                    }
                    function.setName(name, SourceType.USER_DEFINED);
                    function.setComment(comment);
                    functions++;
                } else if ("VTABLE".equals(kind)) {
                    createLabel(address, name, false);
                    setPlateComment(address, comment);
                    vtables++;
                } else if ("SLOT".equals(kind)) {
                    createLabel(address, name, false);
                    setPlateComment(address, comment);
                    slots++;
                }
            }
        }
        println("RTTI labels applied: functions=" + functions +
                ", vtables=" + vtables + ", slots=" + slots + ", missing=" + missing);
    }

    private static long parseAddress(String text) {
        return Long.decode(text);
    }
}

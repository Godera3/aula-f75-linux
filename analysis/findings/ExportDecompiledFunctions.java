
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionIterator;
import ghidra.util.task.TaskMonitor;

import java.io.FileWriter;
import java.io.IOException;

public class ExportDecompiledFunctions extends GhidraScript {

    @Override
    protected void run() throws Exception {
        String outputFilePath = "/home/gabriel/aula-findings/decompiled-all.txt";

        try (FileWriter writer = new FileWriter(outputFilePath)) {
            DecompInterface decompiler = new DecompInterface();
            decompiler.openProgram(currentProgram);

            FunctionIterator functions = currentProgram.getFunctionManager().getFunctions(true);
            while (functions.hasNext() && !monitor.isCancelled()) {
                Function function = functions.next();
                writer.write("FUNCTION: " + function.getName() + " @ " + function.getEntryPoint() + "\n");

                DecompileResults decompResults = decompiler.decompileFunction(function, 0, TaskMonitor.DUMMY);
                if (decompResults.decompileCompleted()) {
                    writer.write(decompResults.getDecompiledFunction().getC() + "\n\n");
                } else {
                    writer.write("Decompilation failed: " + decompResults.getErrorMessage() + "\n\n");
                }
            }
            println("Decompiled functions exported to: " + outputFilePath);
        } catch (IOException e) {
            printerr("Error writing to file: " + e.getMessage());
        }
    }
}

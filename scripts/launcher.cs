using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Windows.Forms;

static class Launcher
{
    static string Quoted(string value)
    {
        return "\"" + value.TrimEnd('\\').Replace("\"", "\\\"") + "\"";
    }

    [STAThread]
    static int Main(string[] arguments)
    {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string python = Path.Combine(root, "runtime\\python\\pythonw.exe");
        bool turkish = System.Globalization.CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "tr";
        if (!File.Exists(python))
        {
            MessageBox.Show(turkish ? "Xtudio klas\u00f6r\u00fc eksik kopyalanm\u0131\u015f. ZIP dosyas\u0131n\u0131n tamam\u0131n\u0131 bir klas\u00f6re \u00e7\u0131kar\u0131p yeniden a\u00e7."
                                    : "The Xtudio folder is incomplete. Extract the whole ZIP file into a folder and try again.", "Xtudio");
            return 2;
        }
        StringBuilder line = new StringBuilder(Quoted(Path.Combine(root, "main.py")));
        foreach (string argument in arguments) line.Append(' ').Append(Quoted(argument));
        ProcessStartInfo info = new ProcessStartInfo(python, line.ToString());
        info.UseShellExecute = false;
        info.WorkingDirectory = root;
        try
        {
            using (Process process = Process.Start(info))
            {
                if (!process.WaitForExit(20000) || process.ExitCode == 0) return 0;
                MessageBox.Show((turkish ? "Xtudio a\u00e7\u0131lamad\u0131. Ayr\u0131nt\u0131 startup.log dosyas\u0131nda, \u015fu klas\u00f6rlerden birinde:\n" : "Xtudio could not start. Details are in startup.log, in one of these folders:\n")
                                + Path.Combine(root, "logs") + "\n"
                                + Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Xtudio\\logs"), "Xtudio");
                return process.ExitCode;
            }
        }
        catch (Exception problem)
        {
            MessageBox.Show(problem.Message, "Xtudio");
            return 2;
        }
    }
}

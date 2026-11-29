using ExcelDbKeyTool;

if (args.Length != 1)
{
    Console.Error.WriteLine("Usage: read-client-key <local-key-file>");
    return 2;
}
try
{
    var result = RunningClient.ReadKey(Console.WriteLine);
    var path = Path.GetFullPath(args[0]);
    Directory.CreateDirectory(Path.GetDirectoryName(path)!);
    File.WriteAllText(path, result.Key.RawSqlCipherKeyHex);
    Console.WriteLine($"Validated key against client ExcelDB; saved locally to {path}. Key value omitted.");
    return 0;
}
catch (Exception ex)
{
    Console.Error.WriteLine(ex.Message);
    return 1;
}

namespace ExcelDbKeyTool
{
    internal sealed record DecodeResult(string RawSqlCipherKeyHex, string DecryptedKeyString);
}

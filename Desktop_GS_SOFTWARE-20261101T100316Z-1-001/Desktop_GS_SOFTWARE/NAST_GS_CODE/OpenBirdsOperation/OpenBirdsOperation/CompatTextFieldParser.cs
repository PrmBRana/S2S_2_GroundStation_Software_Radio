using System;
using System.Collections.Generic;
using System.IO;
using System.Text;

namespace Microsoft.VisualBasic.FileIO
{
    public enum FieldType
    {
        Delimited,
        FixedWidth
    }

    /// <summary>
    /// Lightweight drop-in replacement for Microsoft.VisualBasic.FileIO.TextFieldParser
    /// so OpenBirdsOperation runs on Ubuntu 24.04+ Mono without libmono-microsoft-visualbasic.
    /// </summary>
    public class TextFieldParser : IDisposable
    {
        private readonly StreamReader reader;
        private string[] delimiters = new[] { "," };

        public FieldType TextFieldType { get; set; } = FieldType.Delimited;

        public string[] Delimiters
        {
            get => delimiters;
            set => delimiters = (value != null && value.Length > 0) ? value : new[] { "," };
        }

        public bool EndOfData => reader.EndOfStream;

        public TextFieldParser(string path)
            : this(path, Encoding.UTF8)
        {
        }

        public TextFieldParser(string path, Encoding defaultEncoding)
        {
            reader = new StreamReader(path, defaultEncoding ?? Encoding.UTF8, true);
        }

        public void SetDelimiters(params string[] delim)
        {
            Delimiters = delim;
        }

        public string[] ReadFields()
        {
            if (reader.EndOfStream) return null;
            string line = reader.ReadLine();
            if (line == null) return null;

            char sep = (delimiters != null && delimiters.Length > 0 && !string.IsNullOrEmpty(delimiters[0]))
                ? delimiters[0][0]
                : ',';

            var fields = new List<string>();
            var sb = new StringBuilder();
            bool inQuotes = false;

            for (int i = 0; i < line.Length; i++)
            {
                char c = line[i];
                if (inQuotes)
                {
                    if (c == '"')
                    {
                        if (i + 1 < line.Length && line[i + 1] == '"')
                        {
                            sb.Append('"');
                            i++;
                        }
                        else
                        {
                            inQuotes = false;
                        }
                    }
                    else
                    {
                        sb.Append(c);
                    }
                }
                else
                {
                    if (c == '"')
                    {
                        inQuotes = true;
                    }
                    else if (c == sep)
                    {
                        fields.Add(sb.ToString());
                        sb.Clear();
                    }
                    else
                    {
                        sb.Append(c);
                    }
                }
            }
            fields.Add(sb.ToString());
            return fields.ToArray();
        }

        public void Close()
        {
            reader.Close();
        }

        public void Dispose()
        {
            reader.Dispose();
        }
    }
}

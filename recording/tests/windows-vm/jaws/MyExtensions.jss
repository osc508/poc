; Test helper: writes JAWS's own speech history to a file, then clears it
include "hjconst.jsh"

Script DumpSpeechHistoryForTest()
	var
		string text = GetSpeechHistory(),
		object fso = CreateObject("Scripting.FileSystemObject"),
		object f
	ClearSpeechHistory()
	f = fso.CreateTextFile("C:\\Users\\YOU\\osc508\\jaws-said.txt", TRUE, TRUE)
	f.Write(text)
	f.Close()
EndScript

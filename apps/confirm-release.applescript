on confirmFolderRelease(languageCode)
	if languageCode is "de" then
		set question to "Speicher in ausgewählten Ordnern freigeben?"
		set explanation to "Die Aktion wirkt rekursiv auf Dateien und alle Unterordner. Die Dateien bleiben in Nextcloud erhalten und müssen vor der nächsten lokalen Nutzung erneut heruntergeladen werden."
		set cancelLabel to "Abbrechen"
		set releaseLabel to "Speicher freigeben"
	else
		set question to "Free up space in the selected folders?"
		set explanation to "This affects all files and subfolders. The files will remain in Nextcloud. You’ll need to download them again to use them locally."
		set cancelLabel to "Cancel"
		set releaseLabel to "Free Up Space"
	end if
	try
		display dialog (question & return & return & explanation) with title releaseLabel buttons {cancelLabel, releaseLabel} default button cancelLabel cancel button cancelLabel with icon caution
		return true
	on error number -128
		return false
	end try
end confirmFolderRelease

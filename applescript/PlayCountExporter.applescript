-- Compile this source to PlayCountExporter.scpt at the project root.
on projectDirectory()
    set scriptPath to POSIX path of (path to me)
    -- Script Editor can report the host application instead of the saved script.
    if scriptPath ends with "/Script Editor.app/" then
        tell application "Script Editor" to set scriptPath to path of front document
    end if
    set scriptDirectory to do shell script "/usr/bin/dirname " & quoted form of scriptPath
    if scriptDirectory ends with "/applescript" then
        return do shell script "/usr/bin/dirname " & quoted form of scriptDirectory
    end if
    return scriptDirectory
end projectDirectory

on run
    set projectDir to projectDirectory()
    set musicUtils to load script POSIX file (projectDir & "/AppleMusicUtils.scpt")
    set today to do shell script "/bin/date '+%Y.%m.%d'"
    set exportDir to projectDir & "/WorkingFolder/AllExports/AllExport_" & today
    -- If Music stops partway through, the chart reader must reject the partial snapshot.
    set markerDir to exportDir & "/.incomplete"
    do shell script "/bin/mkdir -p " & quoted form of markerDir
    musicUtils's exportPlaylistPlayCountsInBatch("_ALL_", 500, exportDir)
    do shell script "/bin/rmdir " & quoted form of markerDir
    return exportDir
end run

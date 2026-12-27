-- Use record and unit separators so punctuation and line breaks stay in the metadata.
on textField(fieldValue)
    if fieldValue is missing value then return ""
    return fieldValue as text
end textField

on run argv
    set queryMode to item 1 of argv
    set queryValue to item 2 of argv
    set fieldSeparator to ASCII character 31
    set resultRows to {}

    tell application "Music"
        if queryMode is "title" then
            set selectedTracks to every track of library playlist 1 whose name is queryValue
        else if queryMode is "playlist" then
            set selectedTracks to tracks of playlist queryValue
        else if queryMode is "choose" then
            set chosenName to choose from list (name of playlists) with prompt "Choose playlist:"
            if chosenName is false then return ""
            set selectedTracks to tracks of playlist (item 1 of chosenName)
        else
            error "Unknown query mode: " & queryMode
        end if

        repeat with t in selectedTracks
            set trackID to persistent ID of t
            set trackTitle to my textField(name of t)
            set trackArtist to my textField(artist of t)
            set trackAlbum to my textField(album of t)
            set playCount to played count of t
            if playCount is missing value then set playCount to 0
            set end of resultRows to trackID & fieldSeparator & trackTitle & fieldSeparator & trackArtist & fieldSeparator & trackAlbum & fieldSeparator & playCount
        end repeat
    end tell

    set AppleScript's text item delimiters to ASCII character 30
    return resultRows as text
end run

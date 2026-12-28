// JavaScript for Automation. Read each column in bulk and return only the requested IDs.
function run(argv) {
    const wanted = new Set(argv);
    const tracks = Application("Music").libraryPlaylists[0].tracks;
    const ids = tracks.persistentID();
    const artists = tracks.artist();
    const titles = tracks.name();
    const seconds = tracks.duration();
    const check = tracks.persistentID();
    if ([artists, titles, seconds, check].some(column => column.length !== ids.length)
            || ids.some((id, i) => id !== check[i])) {
        throw new Error("Music library changed during lookup. Please retry.");
    }

    const result = {};
    ids.forEach((id, i) => {
        if (wanted.has(id)) {
            result[id] = [artists[i], titles[i], seconds[i]];
        }
    });
    return JSON.stringify(result);
}

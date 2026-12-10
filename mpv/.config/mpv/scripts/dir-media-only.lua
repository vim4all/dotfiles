-- Opening a folder (`mpv some/dir`, or a folder from a file manager) plays only its
-- media files, in natural order (2 before 10). mpv 0.34 would add every file,
-- .json/.log/.txt included; mpv 0.37+ has `directory-filter` for this.
local utils = require "mp.utils"

local MEDIA = {}
for ext in ([[mp4 m4v mkv webm mov avi wmv flv mpg mpeg ts m2ts mts ogv 3gp gif
              mp3 flac ogg opus m4a aac wav wma]]):gmatch("%S+") do MEDIA[ext] = true end

local function natural_less(a, b)
  local pad = function(s) return s:lower():gsub("%d+", function(d) return ("%012d"):format(tonumber(d)) end) end
  return pad(a) < pad(b)
end

mp.register_event("shutdown", function()
  os.remove(utils.join_path(os.getenv("XDG_RUNTIME_DIR") or "/tmp", ("mpv-dir-%d.m3u"):format(utils.getpid())))
end)

mp.add_hook("on_load", 10, function()
  local path = mp.get_property("stream-open-filename", "")
  if path == "" or path:find("^%a[%w+.-]*://") then return end
  local info = utils.file_info(path)
  if not info or not info.is_dir then return end
  path = utils.join_path(mp.get_property("working-directory", ""), path)   -- absolute: the list lives elsewhere
  local files = {}
  for _, f in ipairs(utils.readdir(path, "files") or {}) do
    local ext = f:match("%.([^.]+)$")
    if ext and MEDIA[ext:lower()] then files[#files + 1] = f end
  end
  table.sort(files, natural_less)
  if #files == 0 then
    mp.msg.warn("no media files in " .. path)
    mp.osd_message("no media files in " .. path, 3)
    return
  end
  -- hand mpv a plain .m3u playlist instead of the folder (mpv 0.34 has no memory:// playlists)
  local dir = os.getenv("XDG_RUNTIME_DIR") or "/tmp"
  local m3u = utils.join_path(dir, ("mpv-dir-%d.m3u"):format(utils.getpid()))
  local fh = io.open(m3u, "w")
  if not fh then return end
  fh:write("#EXTM3U\n")
  for _, f in ipairs(files) do fh:write(utils.join_path(path, f), "\n") end
  fh:close()
  mp.set_property("stream-open-filename", m3u)
end)

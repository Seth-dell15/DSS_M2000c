-- DSS_M2000c telemetry bridge for DCS World.
-- Verify API availability and units in the target aircraft before operational use.

local DSS_CONFIG = {
    host = "127.0.0.1",
    port = 7778,
    interval_seconds = 0.2,
    jsonl_path = nil, -- Optional absolute path, e.g. "C:/DCS-logs/dss.jsonl".
}

local previous_export_start = LuaExportStart
local previous_export_after_next_frame = LuaExportAfterNextFrame
local previous_export_stop = LuaExportStop

local socket_library = nil
local udp_socket = nil
local jsonl_file = nil
local last_sent_at = nil
local send_errors = 0
local record_errors = 0

local function report(message, warning)
    if type(log) == "table" and type(log.write) == "function" then
        local level = warning and (log.WARNING or log.INFO) or log.INFO
        pcall(log.write, "DSS_M2000C", level, tostring(message))
    end
end

local function call_previous(callback, name)
    if type(callback) == "function" then
        local ok, err = pcall(callback)
        if not ok then
            report(name .. " callback failed: " .. tostring(err), true)
        end
    end
end

local function finite_number(value)
    if type(value) ~= "number" or value ~= value then
        return nil
    end
    if value == math.huge or value == -math.huge then
        return nil
    end
    return value
end

local function read_number(api_name, multiplier)
    local getter = _G[api_name]
    if type(getter) ~= "function" then
        return nil
    end

    local ok, value = pcall(getter)
    if not ok then
        return nil
    end
    value = finite_number(value)
    if value == nil then
        return nil
    end
    return finite_number(value * (multiplier or 1))
end

local function json_string(value)
    local escaped = { ['"'] = '\\"', ['\\'] = '\\\\', ['\b'] = '\\b',
        ['\f'] = '\\f', ['\n'] = '\\n', ['\r'] = '\\r', ['\t'] = '\\t' }
    local result = { '"' }
    for index = 1, #value do
        local character = string.sub(value, index, index)
        local byte = string.byte(character)
        if escaped[character] then
            result[#result + 1] = escaped[character]
        elseif byte < 32 then
            result[#result + 1] = string.format("\\u%04x", byte)
        else
            result[#result + 1] = character
        end
    end
    result[#result + 1] = '"'
    return table.concat(result)
end

local function json_value(value)
    local value_type = type(value)
    if value_type == "string" then
        return json_string(value)
    elseif value_type == "boolean" then
        return value and "true" or "false"
    elseif value_type == "number" then
        value = finite_number(value)
        if value == nil then
            return "null"
        end
        local text = string.format("%.10g", value)
        return string.gsub(text, ",", ".")
    elseif value_type == "table" then
        local fields = {}
        for key, child in pairs(value) do
            if type(key) == "string" and child ~= nil then
                fields[#fields + 1] = json_string(key) .. ":" .. json_value(child)
            end
        end
        return "{" .. table.concat(fields, ",") .. "}"
    end
    return "null"
end

local function utc_timestamp(now)
    local seconds = math.floor(now)
    local milliseconds = math.floor((now - seconds) * 1000)
    local date = os.date("!%Y-%m-%dT%H:%M:%S", seconds)
    return string.format("%s.%03dZ", date, milliseconds)
end

local function collect_frame(now)
    local frame = {
        schema_version = 1,
        timestamp = utc_timestamp(now),
    }

    -- DCS Export API airspeeds are read in m/s and normalized to km/h.
    frame.fuel_kg = read_number("LoGetFuelWeight")
    frame.indicated_airspeed_kmh = read_number("LoGetIndicatedAirSpeed", 3.6)
    frame.true_airspeed_kmh = read_number("LoGetTrueAirSpeed", 3.6)
    frame.mach = read_number("LoGetMachNumber")
    frame.altitude_m = read_number("LoGetAltitude")
    frame.vertical_speed_mps = read_number("LoGetVerticalVelocity")

    -- These DCS Export API angles are radians; the telemetry contract uses degrees.
    local radians_to_degrees = 180 / math.pi
    frame.angle_of_attack_deg = read_number("LoGetAngleOfAttack", radians_to_degrees)
    frame.heading_deg = read_number("LoGetHeading", radians_to_degrees)
    frame.pitch_deg = read_number("LoGetPitch", radians_to_degrees)
    frame.roll_deg = read_number("LoGetRoll", radians_to_degrees)

    return frame
end

local function emit_frame()
    if not udp_socket and not jsonl_file then
        return
    end

    local now = os.time()
    if socket_library and type(socket_library.gettime) == "function" then
        local clock_ok, clock_value = pcall(socket_library.gettime)
        if clock_ok and finite_number(clock_value) then
            now = clock_value
        end
    end
    if last_sent_at and now - last_sent_at < DSS_CONFIG.interval_seconds then
        return
    end
    last_sent_at = now

    local ok, payload = pcall(json_value, collect_frame(now))
    if not ok then
        report("Could not encode telemetry frame: " .. tostring(payload), true)
        return
    end

    if udp_socket then
        local send_ok, sent, err = pcall(udp_socket.send, udp_socket, payload)
        if not send_ok or not sent then
            send_errors = send_errors + 1
            if send_errors == 1 or send_errors % 100 == 0 then
                report("UDP send failed (" .. tostring(send_errors) .. "): " ..
                    tostring(err or sent), true)
            end
        end
    end

    if jsonl_file then
        local write_ok, written, write_error = pcall(
            jsonl_file.write,
            jsonl_file,
            payload,
            "\n"
        )
        if not write_ok or not written then
            record_errors = record_errors + 1
            if record_errors == 1 then
                report("JSONL recording failed: " ..
                    tostring(write_error or written), true)
            end
            pcall(jsonl_file.close, jsonl_file)
            jsonl_file = nil
        end
    end
end

local function start_dss_export()
    if type(DSS_CONFIG.host) ~= "string" or DSS_CONFIG.host == "" or
        type(DSS_CONFIG.port) ~= "number" or DSS_CONFIG.port ~= math.floor(DSS_CONFIG.port) or
        DSS_CONFIG.port < 0 or DSS_CONFIG.port > 65535 or
        not finite_number(DSS_CONFIG.interval_seconds) or DSS_CONFIG.interval_seconds <= 0 then
        report("Invalid DSS_CONFIG; telemetry export is disabled", true)
        return
    end

    local ok, library = pcall(require, "socket")
    if ok and type(library) == "table" and type(library.udp) == "function" then
        socket_library = library
        local socket_ok, new_socket = pcall(library.udp)
        if socket_ok and new_socket then
            udp_socket = new_socket
            pcall(udp_socket.settimeout, udp_socket, 0)

            local connect_ok, connected, connect_error = pcall(
                udp_socket.setpeername,
                udp_socket,
                DSS_CONFIG.host,
                DSS_CONFIG.port
            )
            if not connect_ok or not connected then
                report("Could not configure DSS UDP destination: " ..
                    tostring(connect_error or connected), true)
                pcall(udp_socket.close, udp_socket)
                udp_socket = nil
            end
        else
            report("Could not create DSS UDP socket", true)
        end
    else
        report("LuaSocket is unavailable; DSS UDP export is disabled", true)
    end

    if DSS_CONFIG.jsonl_path then
        local file_ok, file = pcall(io.open, DSS_CONFIG.jsonl_path, "a")
        if file_ok and file then
            jsonl_file = file
        else
            report("Could not open optional JSONL capture: " ..
                tostring(file), true)
        end
    end
end

local function stop_dss_export()
    if jsonl_file then
        pcall(jsonl_file.flush, jsonl_file)
        pcall(jsonl_file.close, jsonl_file)
        jsonl_file = nil
    end
    if udp_socket then
        pcall(udp_socket.close, udp_socket)
        udp_socket = nil
    end
end

function LuaExportStart()
    call_previous(previous_export_start, "LuaExportStart")
    start_dss_export()
end

function LuaExportAfterNextFrame()
    call_previous(previous_export_after_next_frame, "LuaExportAfterNextFrame")
    local ok, err = pcall(emit_frame)
    if not ok then
        report("DSS telemetry callback failed: " .. tostring(err), true)
    end
end

function LuaExportStop()
    call_previous(previous_export_stop, "LuaExportStop")
    stop_dss_export()
end

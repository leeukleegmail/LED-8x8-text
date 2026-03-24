import gc
import json
import machine
import socket
import time

from fonts import get_glyph_columns, normalize_message
from matrix import LedMatrix


PIN = 5
WIDTH = 8
HEIGHT = 8
LED_COUNT = WIDTH * HEIGHT

DEFAULT_MESSAGE = "HELLO"
DEFAULT_COLOR = (0, 255, 102)
DEFAULT_BRIGHTNESS = 160
DEFAULT_SPEED_MS = 140
MAX_MESSAGE_LEN = 80
TEXT_Y_OFFSET = 1


STATE = {
	"message": DEFAULT_MESSAGE,
	"color": DEFAULT_COLOR,
	"brightness": DEFAULT_BRIGHTNESS,
	"speed_ms": DEFAULT_SPEED_MS,
	"direction": "left",
}


def html_response(body, status="200 OK", content_type="text/html"):
	return (
		"HTTP/1.1 " + status + "\r\n"
		"Content-Type: " + content_type + "\r\n"
		"Connection: close\r\n\r\n"
		+ body
	)


def parse_hex_color(value):
	if not value:
		return DEFAULT_COLOR

	value = value.strip()
	if len(value) != 7 or value[0] != "#":
		return DEFAULT_COLOR

	try:
		r = int(value[1:3], 16)
		g = int(value[3:5], 16)
		b = int(value[5:7], 16)
		return (r, g, b)
	except ValueError:
		return DEFAULT_COLOR


def parse_form_urlencoded(data):
	out = {}
	if not data:
		return out

	parts = data.split("&")
	for part in parts:
		if "=" not in part:
			continue
		key, value = part.split("=", 1)
		key = key.replace("+", " ")
		value = value.replace("+", " ")
		key = url_decode(key)
		value = url_decode(value)
		out[key] = value
	return out


def url_decode(text):
	result = ""
	i = 0
	length = len(text)
	while i < length:
		ch = text[i]
		if ch == "%" and (i + 2) < length:
			try:
				result += chr(int(text[i + 1 : i + 3], 16))
				i += 3
				continue
			except ValueError:
				pass
		result += ch
		i += 1
	return result


def clamp(value, low, high):
	if value < low:
		return low
	if value > high:
		return high
	return value


def scaled_color(rgb, brightness):
	scale = brightness / 255
	return (int(rgb[0] * scale), int(rgb[1] * scale), int(rgb[2] * scale))


def build_column_stream(message):
	cols = [0] * WIDTH
	for ch in normalize_message(message):
		glyph = get_glyph_columns(ch)
		cols.extend(glyph)
		cols.append(0)
	cols.extend([0] * WIDTH)
	return cols


def draw_window(matrix, columns, offset, color):
	matrix.clear()
	for x in range(WIDTH):
		source = offset + x
		if source < 0 or source >= len(columns):
			continue
		column_bits = columns[source]
		for y in range(7):
			if column_bits & (1 << y):
				matrix.set_pixel(x, y + TEXT_Y_OFFSET, color)
	matrix.show()


def startup_test(matrix):
	matrix.fill((40, 0, 0))
	matrix.show()
	time.sleep_ms(180)
	matrix.fill((0, 40, 0))
	matrix.show()
	time.sleep_ms(180)
	matrix.fill((0, 0, 40))
	matrix.show()
	time.sleep_ms(180)
	matrix.clear()
	matrix.show()


def load_index_html():
	try:
		with open("index.html", "r") as f:
			return f.read()
	except OSError:
		return "<h1>Missing index.html</h1>"


def start_server():
	s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
	s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
	s.bind(("", 80))
	s.listen(2)
	s.settimeout(0.01)
	return s


def handle_request(conn, html):
	try:
		request = conn.recv(2048)
	except OSError:
		return

	if not request:
		return

	text = request.decode("utf-8", "ignore")
	line_end = text.find("\r\n")
	first_line = text[:line_end] if line_end != -1 else text

	if first_line.startswith("GET / "):
		conn.send(html_response(html))
		return

	if first_line.startswith("POST /api/config "):
		body = ""
		sep = text.find("\r\n\r\n")
		if sep != -1:
			body = text[sep + 4 :]
		fields = parse_form_urlencoded(body)
		update_state(fields)
		response = json.dumps(
			{
				"ok": True,
				"message": STATE["message"],
				"speed_ms": STATE["speed_ms"],
				"brightness": STATE["brightness"],
				"direction": STATE["direction"],
			}
		)
		conn.send(html_response(response, content_type="application/json"))
		return

	conn.send(html_response("Not found", status="404 Not Found", content_type="text/plain"))


def update_state(fields):
	if "message" in fields:
		msg = fields["message"].strip()
		if not msg:
			msg = " "
		if len(msg) > MAX_MESSAGE_LEN:
			msg = msg[:MAX_MESSAGE_LEN]
		STATE["message"] = normalize_message(msg)

	if "color" in fields:
		STATE["color"] = parse_hex_color(fields["color"])

	if "brightness" in fields:
		try:
			b = int(fields["brightness"])
			STATE["brightness"] = clamp(b, 0, 255)
		except ValueError:
			pass

	if "speed" in fields:
		try:
			speed = int(fields["speed"])
			STATE["speed_ms"] = clamp(speed, 30, 500)
		except ValueError:
			pass

	if "direction" in fields:
		direction = fields["direction"]
		if direction in ("left", "right"):
			STATE["direction"] = direction


def main():
	pin = machine.Pin(PIN, machine.Pin.OUT)
	matrix = LedMatrix(pin, width=WIDTH, height=HEIGHT, serpentine=True, flip_x=False, flip_y=False)

	startup_test(matrix)

	html = load_index_html()
	server = start_server()

	columns = build_column_stream(STATE["message"])
	offset = 0
	last_frame = time.ticks_ms()
	last_message = STATE["message"]
	last_direction = STATE["direction"]

	print("Web controller ready on port 80")

	while True:
		try:
			conn, _ = server.accept()
			try:
				handle_request(conn, html)
			finally:
				conn.close()
		except OSError:
			pass

		if STATE["message"] != last_message or STATE["direction"] != last_direction:
			columns = build_column_stream(STATE["message"])
			if STATE["direction"] == "left":
				offset = 0
			else:
				offset = len(columns) - WIDTH
			last_message = STATE["message"]
			last_direction = STATE["direction"]

		now = time.ticks_ms()
		if time.ticks_diff(now, last_frame) >= STATE["speed_ms"]:
			color = scaled_color(STATE["color"], STATE["brightness"])
			draw_window(matrix, columns, offset, color)

			if STATE["direction"] == "left":
				offset += 1
				if offset > (len(columns) - WIDTH):
					offset = 0
			else:
				offset -= 1
				if offset < 0:
					offset = len(columns) - WIDTH

			last_frame = now

		gc.collect()
		time.sleep_ms(1)


main()
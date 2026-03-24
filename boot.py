import network

import time

import credentials


def connect_wifi(timeout_s=20):
	wlan = network.WLAN(network.STA_IF)
	wlan.active(True)

	if wlan.isconnected():
		print("WiFi already connected:", wlan.ifconfig()[0])
		return wlan

	print("Connecting WiFi...")
	wlan.connect(credentials.SSID, credentials.PASSWORD)

	started = time.ticks_ms()
	while not wlan.isconnected():
		if time.ticks_diff(time.ticks_ms(), started) > timeout_s * 1000:
			print("WiFi connect timeout; continuing offline")
			return wlan
		time.sleep_ms(500)

	print("Connected WiFi:", wlan.ifconfig()[0])
	return wlan


connect_wifi()

# =================================================================================================
# Contributing Authors:	    Hayden Cook, Mohandass Kannan, and Elias Najjar
# Email Addresses:          hwco227@uky.edu, mka377@uky.edu, and esna222@uky.edu
# Date:                     11/30/26
# Purpose:                  Simulate game, handle clients, and host leaderboard
# =================================================================================================

import socket
import threading
import time
import json
from collections import deque
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import pygame
from cryptography.fernet import Fernet, InvalidToken
from assets.code.helperCode import *

FERNET = Fernet(b"xpg5hCKM6RP-Fxp71EQymasFcJ4gsZL-RkpaEwPUCiw=") # fernet encryption object, key shared with pongClient.py

ip = "0.0.0.0"
gamePort = 65432
leaderboardPort = 80

width = 640
height = 480

topWall = pygame.Rect(-10,0,width+20, 10)
bottomWall = pygame.Rect(-10, height-10, width+20, 10)

# <Who wrote this method>
# Purpose: encode and send message to the client conn
# Pre: can be used anytime but expects the client to be receiving a message
# Post: client receives the message and does what it needs to with it
def sendMessage(conn: socket.socket, message: dict) -> None:
    conn.send(FERNET.encrypt(json.dumps(message).encode())) # encode and send fernet encrypted message to client

def receiveMessage(conn: socket.socket) -> dict:
    data = conn.recv(8192) # return decrypted and loaded dict object from conn
    if not data:
        raise EOFError("Server or player disconnected")
    try:
        payload = FERNET.decrypt(data)
    except InvalidToken as error:
        raise ValueError("Invalid encrypted message") from error
    message = json.loads(payload)
    if not isinstance(message, dict):
        raise ValueError("Expected a JSON object")
    return message

class Game:
    def __init__(self, left: "Player", right: "Player") -> None:
        self.paddles: list[Paddle] = [Paddle(pygame.Rect(10, (height >> 1) - 25, 10, 50)),
                        Paddle(pygame.Rect(width-20, (height >> 1) - 25, 10, 50))]
        self.players: tuple[Player] = (left, right)
        self.score: list[int] = [0, 0]
        self.rematch: list[bool] = [False, False]
        self.ball: Ball = Ball(pygame.Rect(width >> 1, height >> 1, 5, 5), -5, 0)
        self.winRecorded: bool = False
        self.bounce: bool = False

    def winner(self) -> str | None:
        if self.score[0] >= 5:
            return "left"
        elif self.score[1] >= 5:
            return "right"
        else:
            return None

    def update(self) -> None:
        """Advance physics once; callers serialize this with paddle updates."""
        if self.winner():
            if not self.winRecorded:
                if self.score[0] >= 5:
                    players[self.players[0].username.casefold()]["wins"] += 1
                elif self.score[1] >= 5:
                    players[self.players[1].username.casefold()]["wins"] += 1
                self.winRecorded = True
            if self.rematch == [True, True]:
                self.ball.reset(nowGoing="left")
                self.winRecorded = False
                self.rematch = [False, False]
                self.score = [0, 0]
            return

        self.rematch = [False, False]
        self.ball.updatePos()

        # If the ball makes it past the edge of the screen, update score, etc.
        if self.ball.rect.x > width:
            self.score[0] += 1
            self.players[0].info = self.players[1].info = f"score {self.score[0]} {self.score[1]}"
            self.ball.reset(nowGoing="left")
        elif self.ball.rect.x < 0:
            self.score[1] += 1
            self.players[1].info = self.players[1].info = f"score {self.score[0]} {self.score[1]}"
            self.ball.reset(nowGoing="right")

        # If the ball hits a paddle
        if self.ball.rect.colliderect(self.paddles[0]):
            self.bounce = not self.bounce
            self.ball.hitPaddle(self.paddles[0].rect.center[1])
        elif self.ball.rect.colliderect(self.paddles[1].rect):
            self.bounce = not self.bounce
            self.ball.hitPaddle(self.paddles[1].rect.center[1])

        # If the ball hits a wall
        if self.ball.rect.colliderect(topWall) or self.ball.rect.colliderect(bottomWall):
            self.bounce = not self.bounce
            self.ball.hitWall()

class Player:
    def __init__(self, username: str):
        self.username: str = username
        self.game: Game = None
        self.inGame: bool = False

# The lock protects accounts, matchmaking, and game state across threads.
players: dict[str, dict] = {}
clients: set[str] = set()
waiting: deque[Player] = deque()
games: set[Game] = set()
lock = threading.Lock()

def simulate(stopped: threading.Event) -> None:
    deadline = time.monotonic()
    while not stopped.is_set():
        with lock:
            for game in games:
                game.update()
        deadline += 1 / 60
        stopped.wait(max(0, deadline - time.monotonic()))
        if time.monotonic() - deadline > 1 / 60:
            deadline = time.monotonic()

def pairWaiting() -> None:
    while len(waiting) >= 2:
        left = waiting.popleft()
        right = waiting.popleft()
        game = Game(left, right)
        game.player = (left, right)
        games.add(game)
        left.game = right.game = game

def handleClient(conn: socket.socket) -> None:
    clock = pygame.time.Clock()
    player = None
    try:
        user = receiveMessage(conn)
        username = user["username"]
        initials = user["initials"]
        password = user["password"]
        key = username.casefold()
        with lock:
            record = players.get(key)
        if record is not None:
            if password != record["password"] or record["initials"] != initials:
                raise ValueError("Incorrect password or initials for that username.")
        with lock:
            if key in clients:
                raise ValueError("That username is already connected.")
            if record is None:
                record = {"username": username, "initials": initials, "password": password, "wins": 0}
                players[key] = record
            player = Player(username)
            clients.add(key)
            waiting.append(player)
            pairWaiting()
        sendMessage(conn, {"w": width, "h": height})
        receiveMessage(conn)
        while True:
            try:
                if player.game:
                    if not player.inGame:
                        player.inGame = True
                        if player == player.game.players[0]:
                            sendMessage(conn, {"side": "left", "opp": player.game.players[1].username})
                        else:
                            sendMessage(conn, {"side": "right", "opp": player.game.players[0].username})
                        receiveMessage(conn)
                        continue
                    win = player.game.winner()
                    if win:
                        sendMessage(conn, {"winner": win, "rematch": player.game.rematch[1 if player == player.game.players[0] else 0]})
                        if receiveMessage(conn)["again"]: # play again
                            player.game.rematch[0 if player == player.game.players[0] else 1] = True
                    else:
                        if player == player.game.players[0]:
                            sendMessage(conn, {"oppPos": player.game.paddles[1].rect.y, "ballx": player.game.ball.rect.x, "bally": player.game.ball.rect.y, "score": player.game.score, "bounce": player.game.bounce})
                            player.game.paddles[0].rect.y = receiveMessage(conn)["pos"]
                        else:
                            sendMessage(conn, {"oppPos": player.game.paddles[0].rect.y, "ballx": player.game.ball.rect.x, "bally": player.game.ball.rect.y, "score": player.game.score, "bounce": player.game.bounce})
                            player.game.paddles[1].rect.y = receiveMessage(conn)["pos"]
                        player.info = "none"
                else:
                    if player.inGame:
                        player.inGame = False
                    sendMessage(conn, {"message": "wait"})
                    receiveMessage(conn)
                clock.tick(60)
            except AttributeError: # game deleted because opponenet disconnected
                pass
    except ValueError as error:
        try:
            sendMessage(conn, {"error": str(error)})
        except OSError:
            pass
    except (OSError, EOFError):
        pass
    finally:
        if player is not None:
            with lock:
                clients.discard(player.username.casefold())
                if player in waiting:
                    waiting.remove(player)
                if player.game is not None:
                    games.discard(player.game)
                    if player == player.game.player[0]:
                        player.game.players[1].game = None
                        player.game.players[1].inGame = False
                        waiting.append(player.game.players[1])
                    else:
                        player.game.players[0].game = None
                        player.game.players[0].inGame = False
                        waiting.append(player.game.players[0])
                pairWaiting()
        conn.close()

def leaderboardPage() -> bytes:
    with lock:
        records = sorted(({key: p[key] for key in ("username", "initials", "wins")}
                          for p in players.values()),
                         key=lambda p: (-p["wins"], p["username"].casefold()))
    rows = "".join(
        f"<tr><td>{i}</td><td>{escape(p['initials'])}</td>"
        f"<td>{escape(p['username'])}</td><td>{p['wins']}</td></tr>"
        for i, p in enumerate(records, 1))
    if not rows:
        rows = '<tr><td colspan="4">No players yet. Join a game to get started.</td></tr>'
    return ("""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="5"><title>Pong Leaderboard</title>
<style>
body{background:#10151e;color:#edf3ff;font-family:system-ui,sans-serif;margin:0;padding:40px 20px}
main{max-width:800px;margin:auto}h1{font-size:2.5rem;margin-bottom:8px}
p{color:#afbdd3}table{width:100%;border-collapse:collapse;background:#192232;margin-top:30px}
th,td{text-align:left;padding:16px;border-bottom:1px solid #334056}
th{color:#89e2cb}footer{margin-top:24px;color:#afbdd3;font-size:.9rem}
</style></head><body><main><h1>Pong Leaderboard</h1>
<p>Total matches won. Updates every five seconds.</p>
<table><thead><tr><th>Rank</th><th>Initials</th><th>Username</th><th>Wins</th></tr></thead>
<tbody>""" + rows + """</tbody></table>
<footer>Scores are held in memory and reset when the server restarts.</footer>
</main></body></html>""").encode()


class LeaderboardHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        content = leaderboardPage()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, format, *args) -> None:
        pass

def serve() -> None:
    stopped = threading.Event()

    leaderboard = ThreadingHTTPServer((ip, leaderboardPort), LeaderboardHandler)
    threading.Thread(target=leaderboard.serve_forever, daemon=True).start()

    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind((ip, gamePort))
    server.listen()
    server.settimeout(0.25)

    simulation = threading.Thread(target=simulate, args=(stopped,), daemon=True)
    simulation.start()
    try:
        while True:
            try:
                conn, _ = server.accept()
            except socket.timeout:
                continue
            conn.settimeout(5)
            conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            threading.Thread(target=handleClient, args=(conn,), daemon=True).start()
    finally:
        stopped.set()
        leaderboard.shutdown()

if __name__ == "__main__":
    try:
        serve()
    except:
        pass
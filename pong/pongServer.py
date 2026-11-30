# =================================================================================================
# Contributing Authors:	    Hayden Cook, Mohandass Kannan, and Elias Najjar
# Email Addresses:          hwco227@uky.edu, mka377@uky.edu, and esna222@uky.edu
# Date:                     11/30/26
# Purpose:                  Simulate game, handle clients, and host leaderboard
# =================================================================================================

import socket
import threading
import json
from time import perf_counter
from cryptography.fernet import Fernet, InvalidToken
from collections import deque
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import pygame

from assets.code.helperCode import *

FERNET = Fernet(b"xpg5hCKM6RP-Fxp71EQymasFcJ4gsZL-RkpaEwPUCiw=") # fernet encryption object, key shared with pongClient.py

ip = "0.0.0.0"
gamePort = 65432
leaderboardPort = 80

width = 640
height = 480

topWall = pygame.Rect(-10,0,width+20, 10)
bottomWall = pygame.Rect(-10, height-10, width+20, 10)

# Author: <Who wrote this method>
# Purpose: encode and send message to the client conn
# Pre: can be used anytime but expects the client to be receiving a message
# Post: client receives the message and does what it needs to with it
def sendMessage(conn: socket.socket, message: dict) -> None:
    conn.send(FERNET.encrypt(json.dumps(message).encode()))

# Author: <Who wrote this method>
# Purpose: receive and decode message from the client conn
# Pre: can be used anytime but expects the client to be sending a message
# Post: server receives the message and does what it needs to with it
def receiveMessage(conn: socket.socket) -> dict:
    data = conn.recv(8192) # receive data
    if not data: # connection closed and no unread bytes
        raise EOFError("Server or player disconnected")
    try:
        payload = FERNET.decrypt(data) # decrypt data
    except InvalidToken as error: # if invalid fernet token
        raise ValueError("Invalid encrypted message") from error
    return json.loads(payload) # load and return dict

class Game:
    # Author: <Who wrote this method>
    # Purpose: initialize objects in the Game class
    # Pre: Game object is created when waiting has 2 or more people and they are assigned to it
    # Post: the game will be run in simulate() and the game data will be accessed in handleClient()
    def __init__(self, left: "Player", right: "Player") -> None:
        self.paddles: tuple[Paddle] = (Paddle(pygame.Rect(10, (height >> 1) - 25, 10, 50)),
                                      Paddle(pygame.Rect(width-20, (height >> 1) - 25, 10, 50)))
        self.players: tuple[Player] = (left, right)
        self.score: list[int] = [0, 0]
        self.rematch: list[bool] = [False, False] # when game is over, whether each player has requested a rematch or not
        self.ball: Ball = Ball(pygame.Rect(width >> 1, height >> 1, 5, 5), -5, 0)
        self.recordWin: bool = True # whether win has been recorded or win counter needs to be increased
        self.bounce: bool = False # switches to tell client when there was a bounce so it plays a sound

    # Author: <Who wrote this method>
    # Purpose: return the side that won or empty string if game is not over
    # Pre: called when different things will happen depending on if the game is over
    # Post: tells whether or not to update paddle and ball positions and client
    def winner(self) -> str:
        if self.score[0] >= 5: # score >= 5 means that side won
            return "left"
        elif self.score[1] >= 5:
            return "right"
        else: # game still ongoing
            return ""

    # Author: <Who wrote this method>
    # Purpose: record wins, check for rematch, and advance game physics
    # Pre: called for every game every frame to update game state
    # Post: if necessary, a user is accredited a win, a rematch is executed, and ball positions update
    def update(self) -> None:
        win = self.winner()
        if win: # if game is over
            if self.recordWin: # if win has not been recorded yet
                players[self.players[win == "right"].username.casefold()]["wins"] += 1 # player who won is accredited a win
                self.recordWin = False # don't record win more than once
            if self.rematch == [True, True]: # both players want a rematch, reset game
                self.ball.reset(nowGoing="left")
                self.recordWin = True
                self.score = [0, 0]
            return # do not update game further because it is over

        self.rematch = [False, False] # ensure rematch requests are False to ignore lingering requests
        self.ball.updatePos()

        if self.ball.rect.x > width: # ball went off the right side
            self.score[0] += 1 # left scores
            self.ball.reset(nowGoing="left")
        elif self.ball.rect.x < 0:# ball went off the left side
            self.score[1] += 1 # right scores
            self.ball.reset(nowGoing="right")

        if self.ball.rect.colliderect(self.paddles[0]): # ball hit left paddle
            self.bounce = not self.bounce # switch bounce so that client plays sound
            self.ball.hitPaddle(self.paddles[0].rect.center[1])
        elif self.ball.rect.colliderect(self.paddles[1].rect): # ball hit left paddle
            self.bounce = not self.bounce
            self.ball.hitPaddle(self.paddles[1].rect.center[1])

        if self.ball.rect.colliderect(topWall) or self.ball.rect.colliderect(bottomWall): # ball hit a wall
            self.bounce = not self.bounce
            self.ball.hitWall()

class Player:
    # Author: <Who wrote this method>
    # Purpose: initialize objects in the Player class
    # Pre: Player object is created when a user joins and is assigned to that user
    # Post: the player state is used to communicate with the client and update based on opponent
    def __init__(self, username: str):
        self.username: str = username
        self.game: Game = None # the game the player is in
        self.inGame: bool = False # tells whether the player first enters the game

players: dict[str, dict] = {} # registration of all players
clients: set[str] = set() # set of currently connected clients' usernames to check against incoming connections
waiting: deque[Player] = deque() # players waiting for a match
games: set[Game] = set() # set of active games to be updated
lock = threading.Lock() # so that global objects are not changed by multiple threads at once

# Author: <Who wrote this method>
# Purpose: advance every game
# Pre: this function is threaded once so that games run while clients are handled
# Post: every game in games is updated to the next frame for communication with their clients
def simulate() -> None:
    clock = pygame.time.Clock()
    physicsRate = 60
    stepSeconds = 1 / physicsRate
    pendingSeconds = 0.0
    lastUpdateTime = perf_counter()
    while True:
        clock.tick(physicsRate)
        updateTime = perf_counter()
        pendingSeconds += updateTime - lastUpdateTime
        lastUpdateTime = updateTime

        # Catch up in small steps so a slow loop still checks collisions along the way.
        while pendingSeconds >= stepSeconds:
            with lock:
                for game in games:
                    game.update()
            pendingSeconds -= stepSeconds

# Author: <Who wrote this method>
# Purpose: pair waiting players
# Pre: called when a player is added to waiting, when they join or when their opponent leaves
# Post: creates game object with the players and tells the players they are in the game
def pairWaiting() -> None:
    while len(waiting) >= 2:
        left = waiting.popleft()
        right = waiting.popleft()
        game = Game(left, right) # create game with players
        games.add(game) # add to games set
        left.game = right.game = game # assign players their game

# Author: <Who wrote this method>
# Purpose: handle client while it is active
# Pre: threaded for each client as soon as they connect
# Post: handles player's game, opponent, and other globals when they leave
def handleClient(conn: socket.socket) -> None:
    clock = pygame.time.Clock() # clock to set frame rate
    player = None
    try:
        user = receiveMessage(conn) # username, initials, and password
        username = user["username"]
        initials = user["initials"]
        password = user["password"]
        key = username.casefold() # text is displayed in all caps so separate casefolded usernames
        with lock:
            record = players.get(key) # get player record if exists
        if record is not None: # if username has been registered
            if password != record["password"] or record["initials"] != initials:
                raise ValueError("Incorrect password or initials for that username.")
        with lock:
            if key in clients:
                raise ValueError("That username is already connected.")
            if record is None: # new username, register player
                record = {"username": username, "initials": initials, "password": password, "wins": 0}
                players[key] = record
            player = Player(username) # create player object for user
            clients.add(key)
            waiting.append(player)
            pairWaiting() # pair players if 2 are waiting
        sendMessage(conn, {"w": width, "h": height}) # send screen width and height
        receiveMessage(conn) # ignored message, alternate messages to syncronize
        while True:
            try:
                if player.game: # if player is in a game
                    side = player == player.game.players[1] # False (0) if left, True (1) if right
                    win = player.game.winner()
                    if not player.inGame: # if previously not in game
                        player.inGame = True
                        # send side the player is on and oppenent username
                        sendMessage(conn, {"side": "right" if side else "left", "opp": player.game.players[1 - side].username})
                        receiveMessage(conn) # ignore
                    elif win: # left or right won
                        # tell player the side that won and whether opponent wants a rematch
                        sendMessage(conn, {"winner": win, "rematch": player.game.rematch[1 - side]})
                        if receiveMessage(conn)["again"]: # play again
                            player.game.rematch[side] = True
                    else: # empty string means game is ongoing
                        # send other player's paddle y, ball position, score, and bounce
                        sendMessage(conn, {"oppPos": player.game.paddles[1 - side].rect.y, "ballx": player.game.ball.rect.x, "bally": player.game.ball.rect.y, "score": player.game.score, "bounce": player.game.bounce})
                        player.game.paddles[side].rect.y = receiveMessage(conn)["pos"]
                else: # not in game
                    if player.inGame:
                        player.inGame = False
                    sendMessage(conn, {"message": "wait"}) # tell player to wait
                    receiveMessage(conn) # ignore
                clock.tick(60) # max at 60 fps
            except AttributeError: # game deleted because opponenet disconnected
                pass
    except ValueError as error:
        try:
            sendMessage(conn, {"error": str(error)}) # send error message to client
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
                if player.game is not None: # if player was in a game
                    games.discard(player.game)
                    opp = player == player.game.players[0] # 1 if left, 0 if right
                    player.game.players[opp].game = None
                    player.game.players[opp].inGame = False
                    waiting.append(player.game.players[opp])
                pairWaiting()
        conn.close()

# Author: <Who wrote this method>
# Purpose: handle http requests for leaderboard
# Pre: called when server starts so the learderboard is available immediately
# Post: leaderboard is hosted as long as the server is running and updates live
class LeaderboardHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        with lock:
            records = sorted(({key: p[key] for key in ("username", "initials", "wins")}
                                for p in players.values()),
                                key=lambda p: (-p["wins"], p["username"].casefold())) # sorts players by decreasing wins then username
        rows = "".join(
            f"<tr><td>{i}</td><td>{escape(p['initials'])}</td>"
            f"<td>{escape(p['username'])}</td><td>{p['wins']}</td></tr>"
            for i, p in enumerate(records, 1))
        if not rows:
            rows = '<tr><td colspan="4">No players yet. Join a game to get started.</td></tr>'
        content = ("""<!doctype html>
                    <html lang="en">
                        <head>
                            <meta charset="utf-8">
                            <meta name="viewport" content="width=device-width, initial-scale=1">
                            <meta http-equiv="refresh" content="5">
                            <title>Pong Leaderboard</title>
                            <style>
                                body{background:#10151e;color:#edf3ff;font-family:system-ui,sans-serif;margin:0;padding:40px 20px}
                                main{max-width:800px;margin:auto}
                                h1{font-size:2.5rem;margin-bottom:8px}
                                p{color:#afbdd3}
                                table{width:100%;border-collapse:collapse;background:#192232;margin-top:30px}
                                th,td{text-align:left;padding:16px;border-bottom:1px solid #334056}
                                th{color:#89e2cb}
                                footer{margin-top:24px;color:#afbdd3;font-size:.9rem}
                            </style>
                        </head>
                        <body>
                            <main>
                                <h1>Pong Leaderboard</h1>
                                <p>Total matches won. Updates every five seconds.</p>
                                <table>
                                    <thead>
                                        <tr>
                                            <th>Rank</th>
                                            <th>Initials</th>
                                            <th>Username</th>
                                            <th>Wins</th>
                                        </tr>
                                    </thead>
                                    <tbody>""" + rows + """</tbody>
                                </table>
                                <footer>Scores are held in memory and reset when the server restarts.</footer>
                            </main>
                        </body>
                    </html>""").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, format, *args) -> None:
        pass

# Author: <Who wrote this method>
# Purpose: initialize server and sendoff incoming clients
# Pre: called when the program runs
# Post: clients are threaded to handleClient function
def serve() -> None:
    # start leaderboard
    leaderboard = ThreadingHTTPServer((ip, leaderboardPort), LeaderboardHandler)
    threading.Thread(target=leaderboard.serve_forever, daemon=True).start()

    # start clients server
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind((ip, gamePort))
    server.listen()
    server.settimeout(0.25)

    # start game processing
    simulation = threading.Thread(target=simulate, daemon=True)
    simulation.start()

    try:
        while True:
            try:
                conn, _ = server.accept()
            except socket.timeout:
                continue
            conn.settimeout(5)
            conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1) # send messages immediately, good for games
            threading.Thread(target=handleClient, args=(conn,), daemon=True).start()
    finally:
        pass

if __name__ == "__main__":
    try:
        serve()
    except:
        pass
# =================================================================================================
# Contributing Authors:	    Hayden Cook, Mohandass Kannan, and Elias Najjar
# Email Addresses:          hwco227@uky.edu, mka377@uky.edu, and esna222@uky.edu
# Date:                     11/30/26
# Purpose:                  UI for the user and displaying the game. This file is the client side of the project and is responsible for connecting to the server and sending/receiving data.
# =================================================================================================

import pygame
import tkinter as tk
import sys
import socket
import json
from time import perf_counter
from cryptography.fernet import Fernet, InvalidToken

from assets.code.helperCode import *

# Shared key for the LAN demo. Anyone with the client has access to this key.
FERNET = Fernet(b"xpg5hCKM6RP-Fxp71EQymasFcJ4gsZL-RkpaEwPUCiw=")

# Author: <Who wrote this method>
# Purpose: encode and send message to the server
# Pre: can be used anytime but expects the server to be receiving a message
# Post: server receives the message and does what it needs to with it
def sendMessage(client: socket.socket, message: dict) -> None:
    client.send(FERNET.encrypt(json.dumps(message).encode()))

# Author: <Who wrote this method>
# Purpose: receive and decode message from the server
# Pre: can be used anytime but expects the server to be sending a message
# Post: client receives the message and does what it needs to with it
def receiveMessage(client: socket.socket) -> dict:
    data = client.recv(8192) # receive data
    if not data: # connection closed and no unread bytes
        raise EOFError("Server or player disconnected")
    try:
        payload = FERNET.decrypt(data) # decrypt data
    except InvalidToken as error: # if invalid fernet token
        raise ValueError("Invalid encrypted message") from error
    return json.loads(payload) # load and return dict

# Author: Mohandass Kannan, Hayden Cook, and Elias Najjar
# Purpose: Handle player input and display gameplay using server updates.
# Pre: The server has accepted the player, client and stream are open,
#      screen dimensions are valid, and required assets are available.
# Post: The network thread is stopped and Pygame resources are released.
def playGame(screenWidth: int, screenHeight: int, username: str, client: socket.socket) -> None:

    # Initialize Pygame and configure audio
    pygame.mixer.pre_init(44100, -16, 2, 2048)
    pygame.init()

    WHITE = (255, 255, 255)
    clock = pygame.time.Clock() # clock to set frame rate
    scoreFont = pygame.font.Font("./assets/fonts/pong-score.ttf", 32)
    winFont = pygame.font.Font("./assets/fonts/visitor.ttf", 24)
    pointSound = pygame.mixer.Sound("./assets/sounds/point.wav")
    bounceSound = pygame.mixer.Sound("./assets/sounds/bounce.wav")

    # Create the game window and graphics
    screen = pygame.display.set_mode((screenWidth, screenHeight))
    pygame.display.set_caption(f"Pong - {username}")
    centerLine = []
    for i in range(0, screenHeight, 10):
        centerLine.append(pygame.Rect((screenWidth >> 1)-5,i,5,5))

    # Create game objects
    paddleHeight = 50
    paddleWidth = 10
    paddleStartPosY = (screenHeight >> 1)-(paddleHeight >> 1)
    playerPaddleY = float(paddleStartPosY)
    leftPaddle = Paddle(pygame.Rect(10,paddleStartPosY, paddleWidth, paddleHeight))
    rightPaddle = Paddle(pygame.Rect(screenWidth-20, paddleStartPosY, paddleWidth, paddleHeight))
    ball = pygame.Rect(screenWidth >> 1, screenHeight >> 1, 5, 5)
    button = pygame.Rect((screenWidth >> 1) - 110, (screenHeight >> 1) + 45, 220, 46)

    # Author: Mohandass Kannan
    # Purpose: Draw text horizontally centered at the specified vertical position.
    # Pre: screen is initialized, font is loaded, and text is a string.
    # Post: The rendered text is drawn onto screen, ready for display.
    def centered(text, font, y, color=WHITE):
        surface = font.render(text, False, color, (0, 0, 0))
        screen.blit(surface, surface.get_rect(center=(screenWidth >> 1, y)))

    score: list[int] = [0, 0]
    side: str = "left"
    ready: bool = False # ready for rematch
    move: int = 0 # moving up or down
    prevBounce: bool = False # play bounce sound when changed from server

    playerPaddle: Paddle
    oppPaddle: Paddle
    leftUser: str
    rightUser: str

    try:
        lastUpdateTime = perf_counter()
        while True:
            # Handle closing the window, clicking the rematch button, and movement
            clicked = False
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and button.collidepoint(event.pos):
                    clicked = True
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_DOWN:
                        move += 1
                    elif event.key == pygame.K_UP:
                        move -= 1
                elif event.type == pygame.KEYUP:
                    if event.key == pygame.K_DOWN:
                        move -= 1
                    elif event.key == pygame.K_UP:
                        move += 1

            screen.fill((0, 0, 0))

            state = receiveMessage(client)
            updateTime = perf_counter()
            elapsedSeconds = updateTime - lastUpdateTime
            lastUpdateTime = updateTime

            if state.get("message"): # waiting state
                playerPaddleY = float(paddleStartPosY)
                leftPaddle.rect.y = paddleStartPosY
                rightPaddle.rect.y = paddleStartPosY
                score = [0, 0]
                centered("Waiting for opponent", winFont, screenHeight - 35)
                sendMessage(client, {"ignore": None}) # ignored message, alternate messages to syncronize

            elif state.get("side"): # game starting, get side and opponent
                side = state["side"]
                if side == "left":
                    playerPaddle = leftPaddle
                    oppPaddle = rightPaddle
                    leftUser = username
                    rightUser = state["opp"]
                else:
                    playerPaddle = rightPaddle
                    oppPaddle = leftPaddle
                    leftUser = state["opp"]
                    rightUser = username
                playerPaddleY = float(playerPaddle.rect.y)
                sendMessage(client, {"ignore": None}) # ignored

            elif state.get("oppPos"): # in game, update game
                ready = False # ensure ready for rematch is False
                oppPaddle.rect.y = state["oppPos"]
                ball.x = state["ballx"]
                ball.y = state["bally"]
                if state["score"] != score: # score changed
                    score = state["score"]
                    pointSound.play()
                if state["bounce"] != prevBounce: # bounce changed means bounce occured
                    bounceSound.play()
                    prevBounce = state["bounce"]

                # left username
                surface = winFont.render(leftUser, False, WHITE, (0, 0, 0))
                screen.blit(surface, surface.get_rect(center=(screenWidth >> 2, 88)))
                # right username
                surface = winFont.render(rightUser, False, WHITE, (0, 0, 0))
                screen.blit(surface, surface.get_rect(center=(3 * screenWidth >> 2, 88)))

                pygame.draw.rect(screen, WHITE, ball)

                if move:
                    direction = 1 if move > 0 else -1
                    # Convert the original pixels per frame at 60 FPS to pixels per second.
                    playerPaddleY += direction * playerPaddle.speed * 60 * elapsedSeconds
                    playerPaddleY = max(10, min(playerPaddleY, screenHeight - 10 - paddleHeight))
                    playerPaddle.rect.y = round(playerPaddleY)
                for rect in centerLine:
                    pygame.draw.rect(screen, WHITE, rect)
                sendMessage(client, {"pos": playerPaddle.rect.y})
            elif state.get("winner"): # game over, display winner
                playerPaddleY = float(paddleStartPosY)
                leftPaddle.rect.y = paddleStartPosY
                rightPaddle.rect.y = paddleStartPosY
                won = state["winner"] == side
                score[state["winner"] == "right"] = 5 # 0 for left, 1 for right

                centered("You win!" if won else "Opponent wins!", winFont, (screenHeight >> 1) - 25)

                surface = winFont.render(leftUser, False, WHITE, (0, 0, 0))
                screen.blit(surface, surface.get_rect(center=(screenWidth >> 2, 88)))
                surface = winFont.render(rightUser, False, WHITE, (0, 0, 0))
                screen.blit(surface, surface.get_rect(center=(3 * screenWidth >> 2, 88)))

                # rematch
                ready = ready or clicked # ready if previously ready or clicked player again
                pygame.draw.rect(screen, (65, 85, 95) if ready else (30, 125, 95), button, border_radius=6) # button background, green if not pressed, gray if pressed
                label = winFont.render("Ready!" if ready else "Play Again", False, WHITE)
                screen.blit(label, label.get_rect(center=button.center))
                if ready:
                    if state["rematch"]: # both ready
                        rematchStatus = "Starting next game"
                    else: # only you ready
                        rematchStatus = "Waiting for opponent"
                elif state["rematch"]: # only opponent ready
                    rematchStatus = "Opponent wants to play again"
                else: # neither ready
                    rematchStatus = "Both players must click to restart"
                centered(rematchStatus, winFont, button.bottom + 26)
                sendMessage(client, {"again": ready}) # send whether ready or not
            else:
                raise ValueError("Unexpected message from server")

            # draw objects
            pygame.draw.rect(screen, WHITE, leftPaddle)
            pygame.draw.rect(screen, WHITE, rightPaddle)
            updateScore(score[0], score[1], screen, WHITE, scoreFont)

            pygame.display.update()
            clock.tick(60) # max at 60 fps
    finally:
        # Close the network connection and release the Pygame resources.
        client.close()
        pygame.quit()


# Author: Elias Najjar
# Purpose: Connect to the server, submit player information, and start the game.
# Pre: errorLabel and app are valid Tkinter objects, and connection information
#      and player details are provided as strings.
# Post: If joining fails, an error is displayed and the connection is closed.
#       Otherwise, gameplay runs, then connection resources and app are closed.
def joinServer(ip: str, port: str, username: str, initials: str, password: str, errorLabel: tk.Label, app: tk.Tk) -> None:
    username = username.strip()
    initials = initials.strip()
    if len(username) == 0 or len(initials) == 0 or len(password) == 0:
        errorLabel.config(text="All fields are required")
        return

    client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    client.settimeout(5)

    try:
        client.connect((ip, int(port)))

        # Send small messages promptly, need gameplay to be responsive
        client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sendMessage(client, {"username": username, "initials": initials, "password": password}) # send sign in info
        hello = receiveMessage(client) # get width and height or error
        if hello.get("error"):
            errorLabel.config(text=str(hello["error"]))
            return
        sendMessage(client, {"ignore": None}) # ignored
    except (OSError, ValueError, EOFError, OverflowError) as error:
        client.close()
        errorLabel.config(text=str(error)) # display error message
        return

    # Hide the login window and start the game loop.
    app.withdraw()
    try:
        playGame(hello["w"], hello["h"], username, client)
    finally:
        client.close()
        app.quit()

# Author: Mohandass Kannan, Elias Najjar, and Hayden Cook
# Purpose: Display the join screen and let the player enter connection
#          information and submit a request to join the server.
# Pre: Tkinter is available, the logo image exists at the specified asset
#      path, and joinServer is defined.
# Post: The Tkinter event loop has ended. Join requests made through the
#       form are handled by joinServer.
def startScreen() -> None:
    app = tk.Tk()
    app.title("Join Pong")
    image = tk.PhotoImage(file="./assets/images/logo.png")

    titleLabel = tk.Label(image=image)
    titleLabel.grid(column=0, row=0, columnspan=2)

    entries = {}
    for row, (label, default) in enumerate((("Server IP", "127.0.0.1"), ("Server Port", "65432"),
                                            ("Username", ""), ("Initials", ""), ("Password", "")), 1):
        tk.Label(text=label + ":").grid(column=0, row=row, sticky="W", padx=8, pady=5) # create label
        entry = tk.Entry(app, show="*" if label == "Password" else "") # create entry box, show *s for password
        entry.insert(0, default) # set default input
        entry.grid(column=1, row=row) # set row
        entries[label] = entry # get reference to entry

    errorLabel = tk.Label(text="") # label for errors
    errorLabel.grid(column=0, row=7, columnspan=2)

    # join button that calls joinServer() with entry inputs
    tk.Button(text="Join", command=lambda: joinServer(entries["Server IP"].get(), entries["Server Port"].get(),
                                                      entries["Username"].get(), entries["Initials"].get(),
                                                      entries["Password"].get(), errorLabel, app)
                                                      ).grid(column=0, row=6, columnspan=2)

    app.mainloop()

if __name__ == "__main__":
    startScreen()
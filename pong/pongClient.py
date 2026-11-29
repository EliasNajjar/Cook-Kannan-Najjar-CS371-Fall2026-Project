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
from cryptography.fernet import Fernet, InvalidToken

from assets.code.helperCode import *

# Shared key for the LAN demo. Anyone with the client has access to this key.
FERNET = Fernet(b"xpg5hCKM6RP-Fxp71EQymasFcJ4gsZL-RkpaEwPUCiw=")
MAX_LEN = 8192

# Author: Elias Najjar
# Purpose: Convert a message to JSON, encrypt it with Fernet, and send it.
# Pre: client is connected, message is JSON serializable,
#      and FERNET is initialized with the shared key.
# Post: The encrypted message is submitted to the socket for sending.
def sendMessage(client: socket.socket, message: dict) -> None:
    client.send(FERNET.encrypt(json.dumps(message).encode())) # encode and send fernet encrypted message to server

# Author: Elias Najjar
# Purpose: Receive a message from the server, decrypt it with Fernet, and return the decoded JSON object.
# Pre: client is connected and FERNET is initialized with the shared key.
# Post: The decrypted and loaded dict object is returned.
def receiveMessage(client: socket.socket) -> dict:
    data = client.recv(MAX_LEN) # return decrypted and loaded dict object from conn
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
    clock = pygame.time.Clock()
    scoreFont = pygame.font.Font("./assets/fonts/pong-score.ttf", 32)
    winFont = pygame.font.Font("./assets/fonts/visitor.ttf", 24)
    pointSound = pygame.mixer.Sound("./assets/sounds/point.wav")
    bounceSound = pygame.mixer.Sound("./assets/sounds/bounce.wav")

    # Create the game window and graphics

    screen = pygame.display.set_mode((screenWidth, screenHeight))
    pygame.display.set_caption(f"Pong - {username}")
    centerLine = []
    for i in range(0, screenHeight, 10):
        centerLine.append(pygame.Rect((screenWidth/2)-5,i,5,5))

    paddleHeight = 50
    paddleWidth = 10
    paddleStartPosY = (screenHeight/2)-(paddleHeight/2)
    leftPaddle = Paddle(pygame.Rect(10,paddleStartPosY, paddleWidth, paddleHeight))
    rightPaddle = Paddle(pygame.Rect(screenWidth-20, paddleStartPosY, paddleWidth, paddleHeight))
    ball = pygame.Rect(screenWidth // 2, screenHeight // 2, 5, 5)
    button = pygame.Rect(screenWidth // 2 - 110, screenHeight // 2 + 45, 220, 46)

    # Author: Mohandass Kannan
    # Purpose: Draw text horizontally centered at the specified vertical position.
    # Pre: screen is initialized, font is loaded, and text is a string.
    # Post: The rendered text is drawn onto screen, ready for display.
    def centered(text, font, y, color=WHITE):
        surface = font.render(text, False, color, (0, 0, 0))
        screen.blit(surface, surface.get_rect(center=(screenWidth // 2, y)))

    score: list[int] = [0, 0]
    opponent: str = ""
    side: str = "left"
    ready: bool = False
    move = 0
    prevBounce = False

    try:
        while True:
            # Handle closing the window and clicking the rematch button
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

            if state.get("message"):
                leftPaddle.rect.y = paddleStartPosY
                rightPaddle.rect.y = paddleStartPosY
                score = [0, 0]
                centered("Waiting for opponent", winFont, screenHeight - 35)
                sendMessage(client, {"ignore": None})
            elif state.get("side"):
                side = state["side"]
                opponent = state["opp"]
                sendMessage(client, {"ignore": None})
            elif state.get("oppPos"):
                ready = False
                (rightPaddle if side == "left" else leftPaddle).rect.y = state["oppPos"]
                ball.x = state["ballx"]
                ball.y = state["bally"]
                if state["score"] != score:
                    score = state["score"]
                    pointSound.play()
                if state["bounce"] != prevBounce:
                    bounceSound.play()
                    prevBounce = state["bounce"]
                surface = winFont.render(username if side == "left" else opponent, False, WHITE, (0, 0, 0))
                screen.blit(surface, surface.get_rect(center=(screenWidth // 4, 88)))
                surface = winFont.render(opponent if side == "left" else username, False, WHITE, (0, 0, 0))
                screen.blit(surface, surface.get_rect(center=(3 * screenWidth // 4, 88)))
                pygame.draw.rect(screen, WHITE, ball)
                playerPaddle = (leftPaddle if side == "left" else rightPaddle)
                if move > 0:
                    if playerPaddle.rect.bottomleft[1] < screenHeight-10:
                        playerPaddle.rect.y += playerPaddle.speed
                elif move < 0:
                    if playerPaddle.rect.topleft[1] > 10:
                        playerPaddle.rect.y -= playerPaddle.speed
                for rect in centerLine:
                    pygame.draw.rect(screen, WHITE, rect)
                sendMessage(client, {"pos": playerPaddle.rect.y})
            elif state.get("winner"):
                leftPaddle.rect.y = paddleStartPosY
                rightPaddle.rect.y = paddleStartPosY
                won = state["winner"] == side
                score[0 if state["winner"] == "left" else 1] = 5
                centered("You win!" if won else "Opponent wins!", winFont, screenHeight // 2 - 25)
                surface = winFont.render(username if side == "left" else opponent, False, WHITE, (0, 0, 0))
                screen.blit(surface, surface.get_rect(center=(screenWidth // 4, 88)))
                surface = winFont.render(opponent if side == "left" else username, False, WHITE, (0, 0, 0))
                screen.blit(surface, surface.get_rect(center=(3 * screenWidth // 4, 88)))
                ready = ready or clicked
                pygame.draw.rect(screen, (65, 85, 95) if ready else (30, 125, 95), button, border_radius=6)
                label = winFont.render("Ready!" if ready else "Play Again", False, WHITE)
                screen.blit(label, label.get_rect(center=button.center))
                if ready and state["rematch"]:
                    centered("Starting next game", winFont, button.bottom + 26)
                elif ready:
                    centered("Waiting for opponent", winFont, button.bottom + 26)
                elif state["rematch"]:
                    centered("Opponent wants to play again.", winFont, button.bottom + 26)
                else:
                    centered("Both players must click to restart.", winFont, button.bottom + 26)
                sendMessage(client, {"again": ready})
            else:
                raise ValueError("Unexpected message from server")

            pygame.draw.rect(screen, WHITE, leftPaddle)
            pygame.draw.rect(screen, WHITE, rightPaddle)
            updateScore(score[0], score[1], screen, WHITE, scoreFont)

            pygame.display.update()
            clock.tick(60)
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
        sendMessage(client, {"username": username, "initials": initials, "password": password})
        hello = receiveMessage(client)
        if hello.get("error"):
            errorLabel.config(text=str(hello["error"]))
            return
        sendMessage(client, {"ignore": None})
    except (OSError, ValueError, EOFError, OverflowError) as error:
        client.close()
        errorLabel.config(text=str(error))
        return

    # Hide the login window and start the game loop with the server-provided screen dimensions and username.  The game loop will handle closing the window when the game is over.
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
        tk.Label(text=label + ":").grid(column=0, row=row, sticky="W", padx=8, pady=5)
        entry = tk.Entry(app, show="*" if label == "Password" else "")
        entry.insert(0, default)
        entry.grid(column=1, row=row)
        entries[label] = entry

    errorLabel = tk.Label(text="")
    errorLabel.grid(column=0, row=7, columnspan=2)

    tk.Button(text="Join", command=lambda: joinServer(entries["Server IP"].get(), entries["Server Port"].get(),
                                                      entries["Username"].get(), entries["Initials"].get(),
                                                      entries["Password"].get(), errorLabel, app)
                                                      ).grid(column=0, row=6, columnspan=2)

    app.mainloop()

if __name__ == "__main__":
    startScreen()
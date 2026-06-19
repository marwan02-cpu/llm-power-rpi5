from ollama import chat
import socket
import multiprocessing

HOST = "127.0.0.1"
PORT = 65432

messagesToSend = []
prevMessagesLen = 0

def start_gemma():

    stream = chat( 
        model='gemma3', 
        messages=[
        {
            'role': 'user',
            'content': "Notify me when you see a car in the driveway.",
            'images': ['/home/mpu/Thesis/images/image_2025-12-29_03-05-01.jpg']
        },
    ],
    stream=True)

    first_token = False

    for chunk in stream:
        if first_token is False:
            first_token = True
            print("First token")

        messagesToSend.append({"first_token" : True, "message" : chunk['message']['content']})

        print(chunk['message']['content'], end='', flush=True)

def connect_to_socket():
    global prevMessagesLen

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.connect((HOST, PORT))

        while True:
            if len(messagesToSend) != prevMessagesLen and messagesToSend:
                s.sendall(f"{messagesToSend[len(messagesToSend) - 1]}")
                data = s.recv(1024)
                print(f"Received data: {data}")

            prevMessagesLen += 1


if __name__ == "__main__":

    process1 = multiprocessing.Process(target=start_gemma)
    process2 = multiprocessing.Process(target=connect_to_socket)

    process1.start()
    process2.start()

    process1.join()
    process2.join()

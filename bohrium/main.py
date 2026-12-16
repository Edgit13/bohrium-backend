from bohrium.core.assistant import Assistant


def main():
    print("================================")
    print("       BOHRIUM AI ASSISTANT")
    print("================================")

    assistant = Assistant()

    try:
        assistant.start()
    except RuntimeError as error:
        print(f"\n[Error] {error}")
        return

    print("\nBohrium готовий до роботи.")
    print("Команди: /exit, /new, /history\n")

    while True:
        try:
            text = input("You > ").strip()

            if not text:
                continue

            if text == "/exit":
                print("Bohrium завершив роботу.")
                break

            if text == "/new":
                assistant.new_conversation()
                print("[Memory] Новий діалог.")
                continue

            if text == "/history":
                count = len(assistant.history.get_messages()) - 1
                print(f"[Memory] Повідомлень: {count}")
                continue

            answer = assistant.chat(text)
            print(f"\nBohrium > {answer}\n")

        except (KeyboardInterrupt, EOFError):
            print("\nBohrium завершив роботу.")
            break

        except Exception as error:
            print(f"\n[Error] {error}\n")


if __name__ == "__main__":
    main()

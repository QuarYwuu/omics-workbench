"""Local single-process server. Close the terminal or press Ctrl+C to stop."""
import argparse
import threading
import webbrowser

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8767)
    parser.add_argument('--no-browser', action='store_true')
    args = parser.parse_args()
    from app import app
    from waitress import create_server
    app.config['TRUSTED_HOSTS'] = ['127.0.0.1', 'localhost']
    server = None
    for port in range(args.port, min(args.port + 20, 65536)):
        try:
            server = create_server(app, host='127.0.0.1', port=port, threads=8,
                                   max_request_body_size=250 * 1024 * 1024)
            break
        except OSError as exc:
            if exc.errno not in (48, 98, 10048):
                raise
    if server is None:
        raise SystemExit('No free port found. Try --port 9000.')
    url = f'http://127.0.0.1:{port}'
    print(f'\nOmics Workbench: {url}\nKeep this window open. Press Ctrl+C to stop.\n', flush=True)
    if not args.no_browser:
        timer = threading.Timer(1, webbrowser.open, args=(url,))
        timer.daemon = True
        timer.start()
    try:
        server.run()
    except KeyboardInterrupt:
        pass
    finally:
        server.close()

if __name__ == '__main__':
    main()

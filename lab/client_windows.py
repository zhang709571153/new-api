"""Windows bundle entrypoint: existing setup and image tools in one executable."""
import json
import subprocess
import sys

import realyu_images
import setup


if __name__ == '__main__':
    if sys.argv[1:] == ['images']:
        realyu_images.main()
    elif sys.argv[1:] == ['--version']:
        print('Realyu Client 1.3.2 (Windows x64)')
    elif sys.argv[1:] in ([], ['setup']):
        try:
            if not getattr(sys, 'frozen', False):
                raise ValueError('请使用工作台的一键配置命令。')
            setup.main(standalone=True)
        except (ValueError, OSError, subprocess.SubprocessError, json.JSONDecodeError) as error:
            print('配置未完成：' + (str(error) if isinstance(error, ValueError) else type(error).__name__), file=sys.stderr)
            raise SystemExit(1)
    else:
        print('Usage: realyu-client.exe [setup|images|--version]', file=sys.stderr)
        raise SystemExit(2)

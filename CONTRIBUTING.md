# Contributing

[First issues](https://github.com/artemisfox112/LocalCommander-Community/contribute) · [Roadmap](ROADMAP.md) · [Discussions](https://github.com/artemisfox112/LocalCommander-Community/discussions)

**New here?** Pick one issue and leave a comment with your approach. A client check only needs a redacted comment with the versions, the expected result and what happened. Use a disposable project. For a documentation-only change, check the instructions and links in both languages and identify anything you could not verify.

**Можно писать по-русски.** Выберите задачу и напишите в комментарии, что хотите проверить. Для проверки клиента достаточно указать версии, ожидаемый и фактический результат. Используйте тестовую папку и не публикуйте личные данные. Для правок кода создайте ветку в своём форке, добавьте тест и откройте Pull Request в main.

Contributions are welcome through pull requests under the [MIT license](LICENSE). Please keep private data out of examples and reports.

1. Work on a short branch from main. Do not commit generated configuration, a virtual environment or private fixtures.
2. Keep changes small. Include the failure case and a regression test. Update both README files and both locale dictionaries.
3. Run the Windows checks in [docs/TESTING.md](docs/TESTING.md). Use a temporary project. Never run untrusted pull requests in your personal workspace or on a machine that has private credentials.
4. Explain consequences for permissions, local data and supported clients. Mark untested platforms honestly.
5. Submit a pull request. Changes to desktop access, process execution, packaging or approval paths require maintainer review. No automatic merging.

Do not file public issues for sensitive findings. See [SECURITY.md](SECURITY.md).

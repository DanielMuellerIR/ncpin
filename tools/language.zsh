# Der Installer und die fertige Quick Action verwenden dieselbe Sprachwahl.
# Die Quick Action enthält diesen Code, damit sie ohne das Repo funktioniert.
if [[ -z ${NCPIN_LANGUAGE:-} ]]; then
	NCPIN_LANGUAGE="$(/usr/bin/defaults read -g AppleLanguages 2>/dev/null |
		/usr/bin/plutil -extract 0 raw -o - - 2>/dev/null)" || NCPIN_LANGUAGE=en
fi
case "${NCPIN_LANGUAGE:l}" in
	de|de-*|de_*) export NCPIN_LANGUAGE=de ;;
	*) export NCPIN_LANGUAGE=en ;;
esac

ncpin_message() {
	if [[ "$NCPIN_LANGUAGE" == de ]]; then
		print -r -- "$1"
	else
		print -r -- "$2"
	fi
}

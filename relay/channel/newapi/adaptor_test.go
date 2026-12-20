package newapi

import (
	"bytes"
	"encoding/json"
	"io"
	"mime/multipart"
	"net/http"
	"net/http/httptest"
	"testing"

	relaycommon "github.com/QuantumNous/new-api/relay/common"
	relayconstant "github.com/QuantumNous/new-api/relay/constant"
	"github.com/QuantumNous/new-api/relaykit/dto"

	"github.com/gin-gonic/gin"
	"github.com/stretchr/testify/require"
)

func newAPIAudioContext(t *testing.T, method, target, contentType string, body []byte) *gin.Context {
	t.Helper()
	gin.SetMode(gin.TestMode)
	c, _ := gin.CreateTestContext(httptest.NewRecorder())
	c.Request = httptest.NewRequest(method, target, bytes.NewReader(body))
	c.Request.Header.Set("Content-Type", contentType)
	return c
}

func TestConvertAudioRequestDelegatesSpeechToOpenAIAdaptor(t *testing.T) {
	c := newAPIAudioContext(t, http.MethodPost, "/v1/audio/speech", "application/json", nil)
	info := &relaycommon.RelayInfo{RelayMode: relayconstant.RelayModeAudioSpeech}
	req := dto.AudioRequest{Model: "tts-1", Input: "hello", Voice: "alloy", ResponseFormat: "mp3"}

	body, err := (&Adaptor{}).ConvertAudioRequest(c, info, req)
	require.NoError(t, err)
	encoded, err := io.ReadAll(body)
	require.NoError(t, err)
	var got dto.AudioRequest
	require.NoError(t, json.Unmarshal(encoded, &got))
	require.Equal(t, req.Model, got.Model)
	require.Equal(t, req.Input, got.Input)
	require.Equal(t, req.Voice, got.Voice)
	require.Equal(t, req.ResponseFormat, got.ResponseFormat)
}

func TestConvertAudioRequestDelegatesMultipartTranscriptionToOpenAIAdaptor(t *testing.T) {
	var source bytes.Buffer
	writer := multipart.NewWriter(&source)
	require.NoError(t, writer.WriteField("language", "en"))
	part, err := writer.CreateFormFile("file", "sample.wav")
	require.NoError(t, err)
	_, err = part.Write([]byte("synthetic audio"))
	require.NoError(t, err)
	require.NoError(t, writer.Close())

	c := newAPIAudioContext(t, http.MethodPost, "/v1/audio/transcriptions", writer.FormDataContentType(), source.Bytes())
	info := &relaycommon.RelayInfo{RelayMode: relayconstant.RelayModeAudioTranscription}
	body, err := (&Adaptor{}).ConvertAudioRequest(c, info, dto.AudioRequest{Model: "whisper-1"})
	require.NoError(t, err)
	encoded, err := io.ReadAll(body)
	require.NoError(t, err)
	require.Contains(t, c.Request.Header.Get("Content-Type"), "multipart/form-data")
	require.Contains(t, string(encoded), `name="model"`)
	require.Contains(t, string(encoded), "whisper-1")
	require.Contains(t, string(encoded), `filename="sample.wav"`)
	require.Contains(t, string(encoded), "synthetic audio")
}

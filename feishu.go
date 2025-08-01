package main

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"log"
	"net/http"
	"os"
	"regexp"
	"strings"

	lark "github.com/larksuite/oapi-sdk-go/v3"
	larkcore "github.com/larksuite/oapi-sdk-go/v3/core"
	"github.com/larksuite/oapi-sdk-go/v3/event/dispatcher"
	larkim "github.com/larksuite/oapi-sdk-go/v3/service/im/v1"
	larkws "github.com/larksuite/oapi-sdk-go/v3/ws"
)

var (
	gerritLinkRegex    = regexp.MustCompile(`https?://sh-gerrit\.xiaopeng\.local/c/[^/\s]+/[^/\s]+/\+/\d+`)
	jenkinsLinkRegex   = regexp.MustCompile(`https?://sdv-jenkins\.xiaopeng\.local/[^\s"<>:]+`)
	jenkinsStatusRegex = regexp.MustCompile(`(SUCCESS|FAILURE|UNSTABLE)`)
)

// Config 应用配置
type Config struct {
	AppID           string
	AppSecret       string
	DjangoAPIURL    string
	DjangoAuthToken string
}

// MessageContent 消息内容结构
type MessageContent struct {
	Text string `json:"text"`
}

// MessageElement 消息元素结构
type MessageElement struct {
	Tag  string `json:"tag"`
	Text string `json:"text,omitempty"`
	Href string `json:"href,omitempty"`
}

// MessageComment 评论内容结构
type MessageComment struct {
	ID      string `json:"id,omitempty"`
	Content string `json:"content,omitempty"`
	User    struct {
		ID     string `json:"id,omitempty"`
		Name   string `json:"name,omitempty"`
		Avatar string `json:"avatar,omitempty"`
	} `json:"user,omitempty"`
	CreateTime string `json:"create_time,omitempty"`
}

// ParentMessageContent parent message 内容结构
type ParentMessageContent struct {
	Elements [][]MessageElement `json:"elements"`
	Comments []MessageComment   `json:"comments,omitempty"`
}

// JenkinsJob Jenkins 任务信息结构
type JenkinsJob struct {
	URL    string `json:"url"`    // Jenkins 任务链接
	Status string `json:"status"` // 任务状态，如 SUCCESS, FAILURE 等
}

// ParseResult 解析结果结构
type ParseResult struct {
	GerritLinks  []string
	JenkinsLinks []string
	JenkinsJobs  []JenkinsJob
	Comments     []MessageComment
	HasLinks     bool
	HasComments  bool
}

// ParsedMessage 包含消息内容及提取的链接
type ParsedMessage struct {
	Content      string   `json:"content"`      // 原始消息内容
	JenkinsLinks []string `json:"jenkinsLinks"` // 提取的Jenkins链接
}

// 加载配置
func loadConfig() (*Config, error) {
	appID := os.Getenv("APP_ID")
	appSecret := os.Getenv("APP_SECRET")

	if appID == "" || appSecret == "" {
		return nil, fmt.Errorf("APP_ID and APP_SECRET environment variables are required")
	}

	return &Config{
		AppID:           appID,
		AppSecret:       appSecret,
		DjangoAPIURL:    getEnvWithDefault("DJANGO_API_URL", "http://10.99.65.75:8088/api/jenkins/analysis/"),
		DjangoAuthToken: os.Getenv("DJANGO_AUTH_TOKEN"),
	}, nil
}

// 获取环境变量，如果不存在则使用默认值
func getEnvWithDefault(key, defaultValue string) string {
	if value := os.Getenv(key); value != "" {
		return value
	}
	return defaultValue
}

// 从文本中提取 Gerrit 链接
func extractGerritLinksFromText(text string) []string {
	matches := gerritLinkRegex.FindAllString(text, -1)
	if len(matches) > 0 {
		log.Printf("Found %d Gerrit links via regex", len(matches))
	}
	return matches
}

// 从文本中提取 Jenkins 链接
func extractJenkinsLinksFromText(text string) []string {
	var jenkinsLinks []string
	matches := jenkinsLinkRegex.FindAllString(text, -1)

	for _, match := range matches {
		// 清理链接末尾可能的标点符号
		match = strings.TrimRight(match, ",.;:?!)")

		// 确保链接没有重复添加
		isDuplicate := false
		for _, existingLink := range jenkinsLinks {
			if existingLink == match {
				isDuplicate = true
				break
			}
		}

		if !isDuplicate {
			jenkinsLinks = append(jenkinsLinks, match)
		}
	}

	if len(jenkinsLinks) > 0 {
		log.Printf("Found %d Jenkins links via regex", len(jenkinsLinks))
	}
	return jenkinsLinks
}

// 从评论中提取 Jenkins 任务信息
func extractJenkinsJobsFromText(text string, links []string) []JenkinsJob {
	var jenkinsJobs []JenkinsJob

	// 如果没有提供链接，先提取链接
	if len(links) == 0 {
		links = extractJenkinsLinksFromText(text)
	}

	for _, link := range links {
		var status string

		// 1. 尝试精确匹配 "link : STATUS" 格式
		exactPattern := regexp.QuoteMeta(link) + `\s*:\s*([A-Z]+)`
		exactRegex := regexp.MustCompile(exactPattern)
		exactMatches := exactRegex.FindStringSubmatch(text)

		// 2. 尝试查找链接所在行的状态
		var lineStatus string
		for _, line := range strings.Split(text, "\n") {
			if strings.Contains(line, link) {
				statusMatches := jenkinsStatusRegex.FindStringSubmatch(line)
				if len(statusMatches) > 0 {
					lineStatus = statusMatches[0]
					break
				}
			}
		}

		// 3. 尝试在链接附近查找状态
		nearbyPattern := regexp.QuoteMeta(link) + `.*?(SUCCESS|FAILURE|UNSTABLE)`
		nearbyRegex := regexp.MustCompile(nearbyPattern)
		nearbyMatches := nearbyRegex.FindStringSubmatch(text)

		// 确定最终状态
		if len(exactMatches) > 1 {
			status = exactMatches[1]
		} else if lineStatus != "" {
			status = lineStatus
		} else if len(nearbyMatches) > 1 {
			status = nearbyMatches[1]
		}

		jenkinsJobs = append(jenkinsJobs, JenkinsJob{
			URL:    link,
			Status: status,
		})
	}

	return jenkinsJobs
}

// 从父消息中提取所有信息
func extractFromParentMessage(ctx context.Context, client *lark.Client, parentID string) (*ParseResult, error) {
	result := &ParseResult{
		GerritLinks:  []string{},
		JenkinsLinks: []string{},
		JenkinsJobs:  []JenkinsJob{},
		Comments:     []MessageComment{},
	}

	// 获取父消息
	parentMsgResp, err := client.Im.Message.Get(ctx, larkim.NewGetMessageReqBuilder().
		MessageId(parentID).
		Build())
	if err != nil {
		return result, fmt.Errorf("failed to fetch parent message: %w", err)
	}
	if !parentMsgResp.Success() {
		return result, fmt.Errorf("parent message API error: code=%d, msg=%s",
			parentMsgResp.Code, parentMsgResp.Msg)
	}

	rawBody := string(parentMsgResp.RawBody)

	// 解析父消息结构
	var parentResp struct {
		Data struct {
			Items []struct {
				Body struct {
					Content string `json:"content"`
				} `json:"body"`
			} `json:"items"`
		} `json:"data"`
	}

	if err := json.Unmarshal([]byte(rawBody), &parentResp); err != nil {
		return result, nil
	}

	// 检查是否有内容
	if len(parentResp.Data.Items) == 0 {
		return result, nil
	}

	// 解析消息内容
	var parentContent ParentMessageContent
	if err := json.Unmarshal([]byte(parentResp.Data.Items[0].Body.Content), &parentContent); err != nil {
		return result, nil
	}

	// 提取评论
	if len(parentContent.Comments) > 0 {
		result.Comments = parentContent.Comments
		result.HasComments = true

		// 从评论中提取链接
		for _, comment := range parentContent.Comments {
			jenkinsLinks := extractJenkinsLinksFromText(comment.Content)
			if len(jenkinsLinks) > 0 {
				result.JenkinsLinks = append(result.JenkinsLinks, jenkinsLinks...)
				jenkinsJobs := extractJenkinsJobsFromText(comment.Content, jenkinsLinks)
				result.JenkinsJobs = append(result.JenkinsJobs, jenkinsJobs...)
			}
		}
	}

	// 从消息元素中提取链接
	var allText strings.Builder
	gerritLinks := []string{}

	for _, elementGroup := range parentContent.Elements {
		for _, element := range elementGroup {
			if element.Tag == "text" && element.Text != "" {
				allText.WriteString(element.Text)
				allText.WriteString(" ")
			} else if element.Tag == "a" && element.Href != "" {
				if strings.Contains(element.Href, "sh-gerrit.xiaopeng.local") {
					gerritLinks = append(gerritLinks, element.Href)
				}
			}
		}
	}

	// 添加提取到的链接
	if len(gerritLinks) > 0 {
		result.GerritLinks = gerritLinks
		result.HasLinks = true
	} else {
		// 如果从元素中没找到，尝试从文本中提取
		textGerritLinks := extractGerritLinksFromText(allText.String())
		if len(textGerritLinks) > 0 {
			result.GerritLinks = textGerritLinks
			result.HasLinks = true
		}
	}

	// 从文本中提取Jenkins链接和任务
	jenkinsLinks := extractJenkinsLinksFromText(allText.String())
	if len(jenkinsLinks) > 0 {
		result.JenkinsLinks = append(result.JenkinsLinks, jenkinsLinks...)
		jenkinsJobs := extractJenkinsJobsFromText(allText.String(), jenkinsLinks)
		result.JenkinsJobs = append(result.JenkinsJobs, jenkinsJobs...)
		result.HasLinks = true
	}

	return result, nil
}

func sendMessage(ctx context.Context, client *lark.Client, event *larkim.P2MessageReceiveV1, content string) error {
	chatType := "group"
	if event.Event.Message.ChatType != nil {
		chatType = *event.Event.Message.ChatType
	}

	var resp *larkim.CreateMessageResp
	var err error

	switch chatType {
	case "p2p":
		fmt.Println("Sending P2P message")
		resp, err = client.Im.Message.Create(ctx, larkim.NewCreateMessageReqBuilder().
			ReceiveIdType(larkim.ReceiveIdTypeChatId).
			Body(larkim.NewCreateMessageReqBodyBuilder().
				MsgType(larkim.MsgTypeText).
				ReceiveId(*event.Event.Message.ChatId).
				Content(content).
				Build()).
			Build())
		if err != nil {
			return fmt.Errorf("failed to send P2P message: %w", err)
		}
		if !resp.Success() {
			return fmt.Errorf("P2P message API error: code=%d, msg=%s", resp.Code, resp.Msg)
		}
	case "group":
		replyResp, replyErr := client.Im.Message.Reply(ctx, larkim.NewReplyMessageReqBuilder().
			MessageId(*event.Event.Message.MessageId).
			Body(larkim.NewReplyMessageReqBodyBuilder().
				MsgType(larkim.MsgTypeText).
				Content(content).
				Build()).
			Build())
		if replyErr != nil {
			return fmt.Errorf("failed to reply to group message: %w", replyErr)
		}
		if !replyResp.Success() {
			return fmt.Errorf("group message reply API error: code=%d, msg=%s", replyResp.Code, replyResp.Msg)
		}
	default:
		return fmt.Errorf("unsupported chat type: %s", chatType)
	}

	return nil
}

// 构建回复消息
func buildReplyMessage(msgContent MessageContent, isGroupChat bool, senderOpenID string, result *ParseResult) string {
	builder := larkim.NewTextMsgBuilder()

	// 在群组中自动@发送者
	if isGroupChat && senderOpenID != "" {
		builder = builder.AtUser(senderOpenID, "")
	}

	// 添加基本回复内容
	builder = builder.TextLine("收到消息: " + msgContent.Text)

	// 添加提取到的链接信息
	if result.HasLinks || result.HasComments {
		builder = builder.TextLine("📋 从引用消息中提取到以下信息:")

		// 添加 Gerrit 链接
		if len(result.GerritLinks) > 0 {
			builder = builder.TextLine("🔗 Gerrit 链接:")
			for i, link := range result.GerritLinks {
				builder = builder.TextLine(fmt.Sprintf("%d. %s", i+1, link))
			}
		}

		// 添加 Jenkins 链接
		if len(result.JenkinsLinks) > 0 || len(result.JenkinsJobs) > 0 {
			builder = builder.TextLine("🔄 Jenkins 链接:")

			// 如果有带状态的 Jenkins 任务信息，优先展示
			if len(result.JenkinsJobs) > 0 {
				for i, job := range result.JenkinsJobs {
					// 根据状态添加不同的图标
					var statusIcon string
					switch job.Status {
					case "SUCCESS":
						statusIcon = "✅"
					case "FAILURE":
						statusIcon = "❌"
					case "UNSTABLE":
						statusIcon = "⚠️"
					default:
						statusIcon = "❓"
					}
					builder = builder.TextLine(fmt.Sprintf("%d. %s %s: %s", i+1, statusIcon, job.Status, job.URL))
				}
			} else if len(result.JenkinsLinks) > 0 {
				// 如果没有带状态的任务信息，则展示普通的 Jenkins 链接
				for i, link := range result.JenkinsLinks {
					builder = builder.TextLine(fmt.Sprintf("%d. %s", i+1, link))
				}
			}
		}
	} else {
		builder = builder.TextLine("⚠️ 未从引用消息中提取到任何 Gerrit、Jenkins 链接或评论信息。")
	}

	// 构建消息文本
	return builder.Build()
}

// 将多个Jenkins任务信息一次性发送到Django服务器
func sendJobListToDjango(config *Config, jobs []map[string]string, userId, chatId, chatType, messageId string) error {
	// 构造请求数据并转换为JSON

	requestData := map[string]interface{}{
		"urls":       jobs,
		"user_id":    userId,
		"chat_id":    chatId,
		"chat_type":  chatType,
		"message_id": messageId,
	}
	log.Printf("Sending job list to Django: %v", requestData)
	jsonData, err := json.Marshal(requestData)
	if err != nil {
		return fmt.Errorf("failed to marshal job data: %w", err)
	}

	// 创建并配置HTTP请求
	req, err := http.NewRequest("POST", config.DjangoAPIURL, bytes.NewBuffer(jsonData))
	if err != nil {
		return fmt.Errorf("failed to create HTTP request: %w", err)
	}

	req.Header.Set("Content-Type", "application/json")

	// 添加认证Token（如果有）
	if config.DjangoAuthToken != "" {
		req.Header.Set("Authorization", "Token "+config.DjangoAuthToken)
	}

	// 发送请求并处理响应
	client := &http.Client{}
	resp, err := client.Do(req)
	if err != nil {
		return fmt.Errorf("failed to send request: %w", err)
	}
	defer resp.Body.Close()

	// 读取响应内容
	responseBody, err := io.ReadAll(resp.Body)
	if err != nil {
		return fmt.Errorf("failed to read response: %w", err)
	}

	// 检查响应状态
	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		return fmt.Errorf("API error: status=%d, body=%s", resp.StatusCode, string(responseBody))
	}

	log.Printf("Django API response: %s", string(responseBody))
	return nil
}

// 处理接收到的消息
func handleMessage(ctx context.Context, client *lark.Client, event *larkim.P2MessageReceiveV1, config *Config) error {
	// 检查消息类型
	if event.Event.Message.MessageType == nil || *event.Event.Message.MessageType != "text" {
		log.Printf("Skipping non-text message type: %v", event.Event.Message.MessageType)
		return nil
	}

	// 初始化解析结果
	parseResult := &ParseResult{
		GerritLinks:  []string{},
		JenkinsLinks: []string{},
		JenkinsJobs:  []JenkinsJob{},
		Comments:     []MessageComment{},
	}

	// 处理引用消息
	if event.Event.Message.ParentId != nil && *event.Event.Message.ParentId != "" {
		var err error
		parseResult, err = extractFromParentMessage(ctx, client, *event.Event.Message.ParentId)
		if err != nil {
			log.Printf("Error processing parent message: %v", err)
		}
	}

	// 解析消息内容并提取链接
	parsed := parseMessageWithLinks(*event.Event.Message.Content)
	msgContent := MessageContent{Text: parsed.Content}

	// 记录提取到的Jenkins链接
	if len(parsed.JenkinsLinks) > 0 {
		log.Printf("从消息中直接提取到 %d 个Jenkins链接:", len(parsed.JenkinsLinks))
		for i, link := range parsed.JenkinsLinks {
			log.Printf("  链接 %d: %s", i+1, link)

			// 将直接从消息中提取的链接也添加到结果中
			jenkinsJob := JenkinsJob{URL: link}
			parseResult.JenkinsJobs = append(parseResult.JenkinsJobs, jenkinsJob)
			parseResult.JenkinsLinks = append(parseResult.JenkinsLinks, link)
			parseResult.HasLinks = true
		}
	}

	// 处理问题定位请求，发送失败的Jenkins任务到Django
	if strings.Contains(msgContent.Text, "问题定位") && len(parseResult.JenkinsJobs) > 0 {
		// 筛选出不成功的Jenkins任务
		var failedJobs []map[string]string
		for _, job := range parseResult.JenkinsJobs {
			if job.Status != "SUCCESS" {
				failedJobs = append(failedJobs, map[string]string{
					"jenkins_url": job.URL,
					"status":      job.Status,
				})
			}
		}
		log.Printf("不成功的Jenkins任务列表: %v", failedJobs)

		// 发送不成功任务列表到Django
		if len(failedJobs) > 0 {
			// 获取用户ID、聊天ID、聊天类型、消息ID
			userId := ""
			if event.Event.Sender != nil && event.Event.Sender.SenderId != nil && event.Event.Sender.SenderId.OpenId != nil {
				userId = *event.Event.Sender.SenderId.OpenId
			}

			chatId := ""
			if event.Event.Message.ChatId != nil {
				chatId = *event.Event.Message.ChatId
			}

			chatType := ""
			if event.Event.Message.ChatType != nil {
				chatType = *event.Event.Message.ChatType
			}

			messageId := ""
			if event.Event.Message.MessageId != nil {
				messageId = *event.Event.Message.MessageId
			}

			if err := sendJobListToDjango(config, failedJobs, userId, chatId, chatType, messageId); err != nil {
				log.Printf("Error sending failed jobs to Django: %v", err)
			} else {
				log.Printf("Successfully sent %d failed jobs to Django", len(failedJobs))
			}
		} else {
			log.Printf("No failed Jenkins jobs found to send")
		}
	}

	// 获取发送者信息
	var senderOpenID string
	if event.Event.Sender != nil && event.Event.Sender.SenderId != nil && event.Event.Sender.SenderId.OpenId != nil {
		senderOpenID = *event.Event.Sender.SenderId.OpenId
	}

	// 构建回复消息
	isGroupChat := event.Event.Message.ChatType != nil && *event.Event.Message.ChatType == "group"
	content := buildReplyMessage(msgContent, isGroupChat, senderOpenID, parseResult)

	// 发送消息
	return sendMessage(ctx, client, event, content)
}

// 解析消息内容并提取Jenkins链接
func parseMessageWithLinks(content string) ParsedMessage {
	// 解析消息内容
	var msgContent MessageContent
	if err := json.Unmarshal([]byte(content), &msgContent); err != nil {
		log.Printf("Failed to parse message content: %v", err)
		return ParsedMessage{
			Content: "解析消息失败，请发送文本消息",
		}
	}

	// 提取Jenkins链接
	jenkinsLinks := extractJenkinsLinksFromText(msgContent.Text)

	return ParsedMessage{
		Content:      msgContent.Text,
		JenkinsLinks: jenkinsLinks,
	}
}

func main() {
	// 初始化日志
	log.SetFlags(log.LstdFlags | log.Lshortfile)
	log.Println("正在初始化飞书机器人...")

	// 加载配置
	config, err := loadConfig()
	if err != nil {
		log.Fatalf("配置加载失败: %v", err)
	}

	// 创建 Lark 客户端
	client := lark.NewClient(config.AppID, config.AppSecret)

	// 创建事件处理器
	eventHandler := dispatcher.NewEventDispatcher("", "").
		OnP2MessageReceiveV1(func(ctx context.Context, event *larkim.P2MessageReceiveV1) error {
			if err := handleMessage(ctx, client, event, config); err != nil {
				log.Printf("消息处理失败: %v", err)
			}
			return nil
		})

	// 创建并启动 WebSocket 客户端
	wsClient := larkws.NewClient(config.AppID, config.AppSecret,
		larkws.WithEventHandler(eventHandler),
		larkws.WithLogLevel(larkcore.LogLevelDebug),
	)

	log.Println("启动飞书机器人服务...")
	if err := wsClient.Start(context.Background()); err != nil {
		log.Fatalf("启动服务失败: %v", err)
	}
}
